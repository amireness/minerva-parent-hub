import re

from sqlalchemy import inspect

from parenthub.extensions import db
from parenthub.models import ParentInvitation, User


def test_legacy_cli_and_schema_remain_for_local_data(app, client):
    runner = app.test_cli_runner()
    with app.app_context():
        db.session.add(User(email='parent@example.com', password_hash='fictional'))
        db.session.commit()
    assert runner.invoke(args=['init-db']).exit_code == 0
    with app.app_context():
        assert inspect(db.engine).has_table('parent_invitation')
        assert db.session.scalar(db.select(User.email)) == 'parent@example.com'
    args = ['seed-invitations', '--email', 'PARENT@example.com', '--count', '2']
    assert runner.invoke(args=args).exit_code == 1
    result = runner.invoke(args=args, env={'FLASK_DEBUG': '1'})
    assert result.exit_code == 0, result.output
    entries = re.findall(r'(SYN-[0-9A-F]+) invitation code: ([\w-]+)', result.output)
    assert len(entries) == 2 and entries[0] != entries[1]
    for _, code in entries:
        assert client.get('/auth/invite/' + code).location == '/auth/login'
    with app.app_context():
        invitations = db.session.scalars(db.select(ParentInvitation)).all()
        assert {row.code_digest for row in invitations} == {
            ParentInvitation.digest_code(code) for _, code in entries
        }
        assert all(row.accepted_by_id is None for row in invitations)
