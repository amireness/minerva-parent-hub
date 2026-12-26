import json
from datetime import datetime, timezone
from pathlib import Path

from flask import Blueprint, Response, abort, g, redirect, render_template, request, send_from_directory, url_for
from sqlalchemy import or_

from .aid_guidance import GUIDANCE
from .deadline_events import ADMISSIONS_URL, calendar_bytes, homepage_deadline, upcoming_events
from .extensions import db
from .financial_resources import resource_center
from . import dictionary_api
from .models import OfficialDeadline, Resource

bp = Blueprint('main', __name__)
ROOT = Path(__file__).resolve().parent.parent
AID_EXAMPLES = json.loads(Path(__file__).with_name('aid_examples.json').read_text(encoding='utf-8'))
ADMISSIONS_TOPICS = json.loads(Path(__file__).with_name('admissions_guidance.json').read_text(encoding='utf-8'))
LEGACY_AID_STEPS = {
    'start': ('learn', {'topic': 'understand'}),
    'forms': ('learn', {'topic': 'forms'}),
    'records': ('documents', {}),
    'translations': ('translations', {}),
    'review': ('currency', {}),
    'submission': ('learn', {'topic': 'forms'}),
}
@bp.get('/shared-css/<filename>')
def shared_css(filename):
    if filename not in {'styles.css', 'parent-guide.css'}:
        abort(404)
    return send_from_directory(ROOT / 'css', filename)


@bp.get('/')
def home():
    now = datetime.now(timezone.utc)
    return render_template('home.html', title='Home',
                           deadline=homepage_deadline(now), now=now, admissions_url=ADMISSIONS_URL)


@bp.get('/guide')
def guide():
    key = request.args.get('topic', ADMISSIONS_TOPICS[0]['key'])
    topic_index = next((index for index, topic in enumerate(ADMISSIONS_TOPICS) if topic['key'] == key), None)
    if topic_index is None:
        abort(404)
    return render_template('guide.html', title='Admissions', topics=ADMISSIONS_TOPICS, topic_index=topic_index)


@bp.get('/help')
def help_center():
    return render_template('help.html', title='Help')


@bp.get('/financial-aid')
def financial_aid():
    """Render the selected aid view, including an explicit dictionary lookup."""
    focused_category = request.args.get('category')
    view = request.args.get('view')
    if view is None and focused_category:
        view = 'documents'
    if not view or view == 'overview':
        view = 'learn'

    def aid_link(destination, **params):
        return url_for('main.financial_aid', view=destination, **params)

    if view == 'review':
        return redirect(aid_link('tools'))
    if view == 'step':
        step = request.args.get('step', 'start')
        if step == 'dates':
            return redirect(url_for('main.deadlines'))
        if step not in LEGACY_AID_STEPS:
            abort(404)
        destination, params = LEGACY_AID_STEPS[step]
        return redirect(aid_link(destination, **params))
    if view not in {'learn', 'tools', 'documents', 'process', 'glossary', 'translations', 'currency', 'cost', 'arrival', 'decision'}:
        abort(404)
    topics = GUIDANCE['topics']
    topic_keys = [topic['key'] for topic in topics]
    topic_key = request.args.get('topic', topic_keys[0])
    if view == 'learn' and topic_key not in topic_keys:
        abort(404)
    topic_index = topic_keys.index(topic_key) if view == 'learn' else None
    center = None
    if view == 'tools':
        center = resource_center(
            request.args.get('q', '')[:120].strip(),
            request.args.get('country', ''),
            request.args.get('category', ''),
            entry_id=request.args.get('entry', ''),
            section=request.args.get('section', ''),
            group=request.args.get('group', ''),
            kind=request.args.get('kind', ''),
            sort=request.args.get('sort', ''),
        )
        if request.args.get('entry') and not center['selected']:
            abort(404)
        if center['category'] == 'terms' and not center['selected']:
            center['dictionary_word'] = dictionary_api.lookup_word(center['query'])
            if (request.args.get('dictionary') == '1' and center['dictionary_word']
                    and not center['groups'].get('terms')):
                center['dictionary_entry'], center['dictionary_status'] = dictionary_api.lookup(center['dictionary_word'])
    return render_template('aid.html', title='Financial Aid', examples=AID_EXAMPLES,
                           guidance=GUIDANCE, view=view, aid_link=aid_link, topic_index=topic_index,
                           center=center)


@bp.get('/aid-preparation')
def aid_preparation():
    return redirect(url_for('main.financial_aid', view='tools'))


@bp.route('/dashboard', methods=['GET', 'POST'])
@bp.get('/planning')
@bp.get('/account')
@bp.get('/application-progress')
@bp.get('/student/preparation')
@bp.get('/planning/<path:old_page>')
@bp.get('/checklist')
@bp.get('/reminders')
@bp.get('/reminders/<path:old_page>')
@bp.get('/questions')
@bp.get('/questions/<path:old_page>')
@bp.get('/invite/<path:old_page>')
@bp.get('/invitation/<path:old_page>')
@bp.get('/financial-aid/<int:applicant_id>/<category>/open')
def retired(**_):
    return redirect(url_for('cabinet.home' if g.account else 'auth.login'), code=303)


@bp.get('/resources')
def resources():
    query = request.args.get('q', '').strip()[:160]
    topic = request.args.get('topic', '').strip()[:40]
    statement = db.select(Resource)
    if query:
        statement = statement.where(or_(Resource.title.icontains(query, autoescape=True),
                                       Resource.description.icontains(query, autoescape=True)))
    if topic:
        statement = statement.where(Resource.topic == topic)
    topics = db.session.scalars(db.select(Resource.topic).distinct().order_by(Resource.topic)).all()
    return render_template('resources.html', title='Resource library',
                           resources=db.session.scalars(statement.order_by(Resource.title)).all(),
                           query=query, topic=topic, topics=topics)


@bp.get('/deadlines')
def deadlines():
    rows = db.session.scalars(db.select(OfficialDeadline).order_by(OfficialDeadline.id)).all()
    now = datetime.now(timezone.utc)
    return render_template('deadlines.html', title='Deadlines', deadlines=rows,
                           events=upcoming_events(now), now=now, admissions_url=ADMISSIONS_URL)


@bp.get('/deadlines/<slug>.ics')
def deadline_calendar(slug):
    now = datetime.now(timezone.utc)
    event = next((event for event in upcoming_events(now) if event.slug == slug), None)
    if event is None:
        abort(404)
    return Response(calendar_bytes(event, now), content_type='text/calendar; charset=utf-8',
                    headers={'Content-Disposition': f'attachment; filename="{event.slug}.ics"'})
