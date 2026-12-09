def test_obsolete_planning_is_unavailable_and_data_is_preserved(app, client):
    from parenthub.extensions import db
    from parenthub.models import ParentQuestion

    assert app.test_cli_runner().invoke(args=['seed-demo']).exit_code == 0
    assert client.get('/planning').location == '/auth/login'
    assert client.get('/questions/1/edit').location == '/auth/login'
    assert client.post('/questions/new', data={'body': 'Replacement text'}).status_code == 405
    with app.app_context():
        assert db.session.scalar(db.select(db.func.count()).select_from(ParentQuestion)) == 1
