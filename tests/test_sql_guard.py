import pytest

from app.database import connection_options
from app.schema import Schema, Table
from app.sql_guard import UnsafeQuery, validate_select


@pytest.fixture
def schema():
    return Schema({
        ('sales', 'inventory'): Table('sales', 'inventory', {'id': 'int', 'quantity': 'int'}, ()),
        ('sales', 'clients'): Table('sales', 'clients', {'id': 'int', 'full_name': 'text', 'phone': 'text'}, ()),
        ('sales', 'branches'): Table('sales', 'branches', {'id': 'int', 'phone': 'text'}, ()),
    })


@pytest.mark.parametrize('query', [
    'SELECT quantity FROM sales.inventory WHERE id = 1',
    'SELECT COUNT(*) FROM sales.inventory',
    'WITH x AS (SELECT id, quantity FROM sales.inventory) SELECT sum(quantity) FROM x',
    'SELECT b.phone FROM sales.branches b JOIN sales.clients c ON b.id = c.id',
])
def test_accept_read_only_select(schema, query):
    assert validate_select(query, schema)


@pytest.mark.parametrize('query', [
    'DELETE FROM sales.inventory',
    'SELECT id FROM sales.inventory; SELECT 1',
    'WITH deleted AS (DELETE FROM sales.inventory RETURNING id) SELECT id FROM deleted',
    'SELECT id INTO stolen FROM sales.inventory',
    'SELECT id FROM sales.inventory FOR UPDATE',
    'SELECT * FROM sales.clients',
    'SELECT c.* FROM sales.clients c',
    'SELECT c FROM sales.clients c',
    'SELECT full_name FROM sales.clients',
    'SELECT c.phone FROM sales.clients c',
    'SELECT c.leak FROM sales.clients AS c(id, leak, phone)',
    'SELECT id FROM sales.clients WHERE phone = \'secret\'',
    'SELECT pg_read_file(\'/etc/passwd\') FROM sales.inventory',
    'SELECT pg_sleep(60) FROM sales.inventory',
    'SELECT public.count(id) FROM sales.inventory',
    'SELECT relname FROM pg_catalog.pg_class',
    'SELECT quantity FROM inventory',
    'SELECT id FROM sales.nonexistent',
    'SELECT 42',
])
def test_reject_unsafe_queries(schema, query):
    with pytest.raises(UnsafeQuery):
        validate_select(query, schema)


def test_database_url():
    options = connection_options('postgresql://reader:p%40ss@db.example.com:5432/example?sslmode=require')
    assert options['password'] == 'p@ss'
    assert options['sslmode'] == 'require'
    with pytest.raises(ValueError):
        connection_options('postgresql://reader:pw@db.example.com/example?options=-c%20search_path%3Dpublic')


def test_direct_answer_requires_data_projection(schema):
    query = "SELECT format('Available: %s', quantity) AS answer FROM sales.inventory WHERE id = 1"
    assert validate_select(query, schema, direct=True)
    with pytest.raises(UnsafeQuery):
        validate_select("SELECT 'Available: 100' AS answer FROM sales.inventory", schema, direct=True)
    with pytest.raises(UnsafeQuery):
        validate_select('SELECT quantity FROM sales.inventory', schema, direct=True)
