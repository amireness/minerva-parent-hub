from datetime import datetime, timedelta, timezone

def test_unconfirmed_deadlines_have_source_and_no_calendar(client):
    for path, notice in (('/', 'No upcoming deadline with a verified cutoff.'),
                         ('/deadlines', 'Official tables omit calendar years.')):
        page = client.get(path).text
        assert notice in page
        assert 'https://www.minerva.edu/undergraduate/admissions/' in page
        assert 'Add to Calendar' not in page
    assert client.get('/deadlines/unconfirmed.ics').status_code == 404


def test_calendar_uses_verified_instant_and_rejects_expired_or_incomplete(app, client):
    now = datetime.now(timezone.utc)
    target = (now + timedelta(days=2)).astimezone(timezone(timedelta(hours=-8))).replace(microsecond=0)
    event = {'slug': 'verified-test', 'title': 'Test deadline, admissions', 'at': target.isoformat(),
             'source': 'https://www.minerva.edu/undergraduate/admissions/',
             'verified_on': now.date().isoformat()}
    app.config['EXACT_DEADLINES'] = [
        event, dict(event, slug='expired', at=(now - timedelta(days=1)).isoformat()),
        dict(event, slug='missing-zone', at=target.replace(tzinfo=None).isoformat()),
        dict(event, slug='wrong-source', source='https://example.org/'),
    ]
    for path in ('/', '/deadlines'):
        page = client.get(path).text
        assert 'UTC-08:00' in page
        assert 'data-deadline=' in page and 'Due soon' in page
        assert '/deadlines/verified-test.ics' in page
        assert '/deadlines/expired.ics' not in page
    response = client.get('/deadlines/verified-test.ics')
    assert response.status_code == 200
    assert response.mimetype == 'text/calendar'
    assert response.headers['Content-Disposition'] == 'attachment; filename="verified-test.ics"'
    assert b'BEGIN:VCALENDAR\r\n' in response.data
    assert b'SUMMARY:Test deadline\\, admissions\r\n' in response.data
    utc = target.astimezone(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    assert f'DTSTART:{utc}\r\n'.encode() in response.data
    assert all(len(line) <= 75 for line in response.data.split(b'\r\n'))
    for slug in ('expired', 'missing-zone', 'wrong-source'):
        assert client.get(f'/deadlines/{slug}.ics').status_code == 404


def test_help_keeps_official_public_contacts(client):
    for path in ('/help', '/guide', '/deadlines', '/financial-aid'):
        page = client.get(path)
        assert page.status_code == 200
        assert 'class="help-nav" href="/help"' in page.text
    page = client.get('/help').text
    assert 'mailto:admissions@minerva.edu' in page
    assert 'mailto:newstudentaid@minerva.edu' in page
    assert 'href="/questions"' not in page
    assert 'https://www.minerva.edu/faqs/" target="_blank" rel="noopener noreferrer"' in page
