from pglast import ast, parse_sql
from pglast.stream import RawStream
from pglast.visitors import Visitor

from app.schema import Schema, Table


class UnsafeQuery(ValueError):
    """The proposed statement falls outside the permitted read-only SQL subset."""


# Restrict explicit function calls to ordinary PostgreSQL analytical operations.
SAFE_FUNCTIONS = set('''
    abs avg bool_and bool_or btrim ceil ceiling char_length concat concat_ws count format
    date_part date_trunc extract floor greatest least length lower ltrim max min
    mod nullif position regexp_replace regexp_match replace round rtrim split_part
    strpos substr substring sum to_char to_date to_timestamp trim upper
    array_agg array_length cardinality string_agg json_agg jsonb_agg
    json_extract_path json_extract_path_text jsonb_extract_path jsonb_extract_path_text
    json_array_length jsonb_array_length jsonb_typeof json_typeof
    row_number rank dense_rank lag lead first_value last_value
    now age make_date make_interval timezone
'''.split())


class Relations(Visitor):
    def __init__(self, schema: Schema):
        self.schema = schema
        self.ctes: set[str] = set()
        self.relations: list[ast.RangeVar] = []
        self.tables: list[Table] = []
        self.aliases: dict[str, list[Table]] = {}

    def visit_CommonTableExpr(self, ancestors, node):
        self.ctes.add(node.ctename)

    def visit_RangeVar(self, ancestors, node):
        self.relations.append(node)

    def resolve(self):
        for relation in self.relations:
            if relation.catalogname:
                raise UnsafeQuery('Cross-database references are forbidden.')
            if relation.schemaname is None and relation.relname in self.ctes:
                continue
            table = self.schema.tables.get((relation.schemaname, relation.relname))
            if table is None:
                raise UnsafeQuery('Use only discovered, schema-qualified relations.')
            if relation.alias and relation.alias.colnames:
                raise UnsafeQuery('Renaming base-table columns is forbidden.')
            self.tables.append(table)
            alias = relation.alias.aliasname if relation.alias else relation.relname
            for name in {alias, relation.relname}:
                self.aliases.setdefault(name, []).append(table)


class Guard(Visitor):
    def __init__(self, relations: Relations):
        self.relations = relations
        self.private = set().union(*(t.private_columns for t in relations.tables))

    def visit_SelectStmt(self, ancestors, node):
        if node.intoClause or node.lockingClause:
            raise UnsafeQuery('SELECT INTO and row locks are forbidden.')

    def visit_CommonTableExpr(self, ancestors, node):
        if not isinstance(node.ctequery, ast.SelectStmt):
            raise UnsafeQuery('A CTE must also be a SELECT.')

    def visit_FuncCall(self, ancestors, node):
        names = [part.sval.lower() for part in node.funcname]
        if names[-1] not in SAFE_FUNCTIONS or (len(names) > 1 and names[:-1] != ['pg_catalog']):
            raise UnsafeQuery('Function is outside the permitted analytical subset.')

    def visit_RangeFunction(self, ancestors, node):
        raise UnsafeQuery('Table-valued functions are forbidden.')

    def visit_A_Star(self, ancestors, node):
        raise UnsafeQuery('Select explicit columns instead of using a wildcard.')

    def visit_ColumnRef(self, ancestors, node):
        names = [field.sval for field in node.fields if isinstance(field, ast.String)]
        if not names:
            return
        column = names[-1]
        if len(names) == 1 and column in self.relations.aliases:
            raise UnsafeQuery('Whole-row references are forbidden.')
        # Protect private columns even if they are filtered rather than returned.
        if column in self.private:
            tables = self.relations.aliases.get(names[-2], []) if len(names) > 1 else []
            if not tables or any(column in table.private_columns for table in tables):
                raise UnsafeQuery('Private customer information is forbidden.')


class DataProjection(Visitor):
    """Detect a column or COUNT(*) in a direct answer expression."""

    def __init__(self):
        self.grounded = False

    def visit_ColumnRef(self, ancestors, node):
        self.grounded = True

    def visit_FuncCall(self, ancestors, node):
        if node.agg_star and node.funcname[-1].sval.lower() == 'count':
            self.grounded = True


def validate_select(statement: str, schema: Schema, direct: bool = False) -> str:
    if not isinstance(statement, str) or len(statement) > 12000:
        raise UnsafeQuery('Invalid query length.')
    try:
        parsed = parse_sql(statement)
    except Exception as exc:
        raise UnsafeQuery('Invalid PostgreSQL syntax.') from exc
    if len(parsed) != 1 or not isinstance(parsed[0].stmt, ast.SelectStmt):
        raise UnsafeQuery('Only one SELECT statement is allowed.')
    query = parsed[0].stmt
    relations = Relations(schema)
    relations(query)
    relations.resolve()
    if not relations.tables:
        raise UnsafeQuery('A query must use a discovered database relation.')
    Guard(relations)(query)
    if direct:
        targets = query.targetList or ()
        if len(targets) != 1 or targets[0].name != 'answer':
            raise UnsafeQuery('A direct query needs a single explicitly named answer column.')
        projection = DataProjection()
        projection(targets[0].val)
        if not projection.grounded:
            raise UnsafeQuery('The answer must be computed from database columns.')
    return RawStream()(query)
