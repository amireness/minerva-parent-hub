from parenthub.extensions import db
from parenthub.models import AidDocument, AidPreparation, SyntheticApplicant, User


def test_public_examples_survive_retirement(client):
    response = client.get('/financial-aid?view=documents')
    assert response.status_code == 200
    assert 'Records Minerva asks for' in response.text
    assert 'Income and tax records' in response.text
    assert 'Category details' in response.text
    assert 'Add document' not in response.text


def test_legacy_aid_rows_survive_initialization(app, client):
    with app.app_context():
        db.session.add_all([User(id=1, email='legacy@example.com', password_hash='fictional'),
                            SyntheticApplicant(id=1, application_number='SYN-EXAMPLE')])
        db.session.flush()
        db.session.add(AidPreparation(parent_id=1, applicant_id=1, category='income-tax',
                                      status='ready', location='paper', shared=True))
        db.session.commit()
    assert app.test_cli_runner().invoke(args=['init-db']).exit_code == 0
    assert client.get('/financial-aid/1/income-tax/open').location == '/auth/login'
    with app.app_context():
        assert db.session.get(AidPreparation, (1, 1, 'income-tax')).shared
        assert db.session.get(AidDocument, (1, 1, 'income-tax')) is None
