"""Private cabinet routes. All resource lookups start at the signed-in user's Drive."""

import time
from collections import defaultdict
from datetime import datetime, timezone
from uuid import uuid4

from flask import Blueprint, abort, current_app, flash, g, jsonify, redirect, render_template, request, url_for

from . import google_api as google
from .auth import sessions
from .cabinet_store import (CabinetError, FIELDS, FILE_TYPES, SLOTS, TEXT_LIMIT, Store, drive_id,
                            file_type, record_id)

bp = Blueprint('cabinet', __name__, url_prefix='/records')
TITLE = 'My Financial Aid Records'


def page(**context):
    g.google_authorization_form = bool(context.get('connect'))
    return render_template('cabinet.html', title=TITLE, **context)


@bp.before_request
def account_required():
    if not g.account:
        return redirect(url_for('auth.login'))


@bp.app_template_global()
def cabinet_url(year=None):
    return url_for('cabinet.home', year=year)


def store_for_request():
    with sessions().lock:
        grant = g.cabinet_session.get('drive')
        if not grant or grant['until'] <= time.time():
            if grant:
                g.cabinet_session.pop('drive', None)
                g.cabinet_session['drive_expired'] = True
            return None
    return Store(google.Drive(grant['token']), g.account['sub'])


def loaded():
    store = store_for_request()
    root = store.root() if store else None
    if not root:
        raise CabinetError('Connect Google Drive and open your cabinet first.', 409)
    head, data = store.head(root)
    return store, root, head, data


@bp.errorhandler(CabinetError)
def cabinet_error(error):
    return page(error=str(error)), error.status


@bp.errorhandler(google.GoogleError)
def drive_error(error):
    if error.status == 401:
        with sessions().lock:
            g.cabinet_session.pop('drive', None)
            g.cabinet_session['drive_expired'] = True
        return page(error='Drive authorization expired. Reconnect to continue.', connect=True, reconnect=True), 401
    message, status = {
        403: ('Google Drive refused the request. Check permissions and available Drive storage.', 403),
        404: ('A cabinet file is missing or unavailable in Google Drive.', 404),
        409: ('This cabinet changed elsewhere. Open your records and review the latest version before retrying.', 409),
        413: ('A file or cabinet record exceeds the supported size.', 413),
        422: ('Drive returned unreadable cabinet metadata. Check the Parent Hub folder.', 422),
        429: ('Google Drive is limiting requests. Wait before trying again.', 429),
        507: ('Google Drive is out of storage. Check your Drive storage before retrying.', 507),
    }.get(error.status, ('Google Drive could not finish this request. Check your records before retrying.', 503))
    return page(error=message), status


@bp.get('')
def home():
    store = store_for_request()
    if not store:
        return page(connect=True, reconnect=g.cabinet_session.get('drive_expired', False))
    root = store.root()
    if not root:
        return page(initialize=True)
    try:
        head, data = store.head(root)
    except CabinetError:
        pending = g.cabinet_session.get('setup')
        if pending and root['id'] == pending[0]:
            return page(initialize=True, error='Cabinet setup was interrupted. Try creating the folder again.')
        raise
    years = ordered_years(data)
    selected = request.args.get('year', years[0][0] if years else None)
    if selected is not None and selected not in data['years']:
        abort(404)
    year = data['years'].get(selected)
    previous = next((key for key, row in years if year and row['start'] < year['start']), None)
    return page(root=root, years=years, selected=selected, year=year, previous=previous, head=head,
                documents=documents_for(data, selected), reports=reports_for(data, selected),
                outcome=data['outcomes'].get(selected),
                pending_trash={file_id: data['documents'][item]['title']
                               for file_id, item in data.get('pending_trash', {}).items()})


@bp.post('/initialize')
def initialize():
    store = store_for_request()
    if not store:
        return redirect(cabinet_url(), code=303)
    with current_app.extensions['cabinet_write_lock']:
        pending = g.cabinet_session.get('setup')
        if not pending:
            if store.root():
                raise CabinetError('A cabinet folder already exists. Open your records to continue.', 409)
            pending = tuple(store.drive.reserve() for _ in range(3))
            g.cabinet_session['setup'] = pending
        store.initialize(pending)
        del g.cabinet_session['setup']
    flash('Your cabinet folder is ready in Google Drive.')
    return redirect(cabinet_url(), code=303)


def ordered_years(data):
    return sorted(data['years'].items(), key=lambda pair: pair[1]['start'], reverse=True)


def documents_for(data, year):
    return {key: row for key, row in data['documents'].items() if year in row['years']}


def reports_for(data, year):
    return {key: row for key, row in data['reports'].items() if row['year'] == year}


def year_or_404(data, year):
    if year not in data['years']:
        abort(404)
    return data['years'][year]


def lookup(data, kind, year, item):
    if kind == 'year':
        return data['years'][year]
    if kind == 'outcome':
        return data['outcomes'].get(year, {})
    collection = documents_for(data, year) if kind == 'documents' else reports_for(data, year)
    if item == 'new':
        return {}
    if item not in collection:
        abort(404)
    return collection[item]


def form_context(data, kind, year, entry, head, attempt, **kwargs):
    return render_template('cabinet_form.html', kind=kind, year=year, entry=entry, head=head,
                           attempt=attempt, fields=FIELDS[kind], slots=SLOTS,
                           years=ordered_years(data), documents=documents_for(data, year),
                           **kwargs)


def values(kind):
    result = {key: request.form.get(key, '').strip() for key in FIELDS[kind]}
    if any(len(value) > TEXT_LIMIT for value in result.values()):
        raise CabinetError('Keep each field to 2,000 characters or fewer.')
    if kind in ('documents', 'reports') and not result['title']:
        raise CabinetError('Enter a name or term.')
    if result.get('date'):
        try:
            if datetime.strptime(result['date'], '%Y-%m-%d').date().isoformat() != result['date']:
                raise ValueError
        except ValueError:
            raise CabinetError('Enter a valid date.') from None
    return result


def require_head(head):
    if request.form.get('head') != head:
        raise CabinetError('This cabinet changed elsewhere. Open your records and review the latest version before retrying.', 409)


def reservation(store, head, attempt, slot):
    if not record_id(attempt):
        abort(400)
    key = (head, attempt, slot)
    pending = g.cabinet_session.setdefault('pending', {})
    if key not in pending:
        if len(pending) >= 32:
            pending.pop(next(iter(pending)))
        pending[key] = store.drive.reserve()
    return pending[key]


@bp.route('/year/new', methods=['GET', 'POST'])
def new_year():
    if request.method == 'GET':
        _, _, head, data = loaded()
        return form_context(data, 'year', None, {}, head, uuid4().hex, title='Create academic year')
    with current_app.extensions['cabinet_write_lock']:
        store, root, head, data = loaded()
        require_head(head)
        attempt = request.form.get('attempt')
        entry = values('year')
        try:
            start = int(request.form.get('start', ''))
            if not 1900 <= start <= 2200:
                raise ValueError
        except ValueError:
            raise CabinetError('Enter a starting year from 1900 to 2200.') from None
        existing = next((key for key, row in data['years'].items() if row['start'] == start), None)
        if existing:
            raise CabinetError('That academic year already exists.', 409)
        key = uuid4().hex
        folder = store.year_folder(root['id'], start, reservation(store, head, attempt, 'year'))
        data['years'][key] = {'start': start, 'folder': folder, 'name': entry['name'] or f'AY {start}–{start + 1}'}
        store.save(root, head, data)
    flash('Academic year created.')
    return redirect(cabinet_url(key), code=303)


def selected_ids(name, available):
    selection = list(dict.fromkeys(request.form.getlist(name)))
    if any(value not in available for value in selection):
        raise CabinetError('One of the selected records is unavailable. Reload and try again.', 409)
    return selection


def document_changes(store, root, data, year, head, attempt, entry, current, item):
    years = selected_ids('years', data['years'])
    if year not in years:
        raise CabinetError('Keep this document in the academic year you are editing.')
    dependent_years = {row['year'] for collection in ('reports', 'outcomes')
                       for row in data[collection].values() if item in row['documents']}
    if dependent_years - set(years):
        raise CabinetError('Remove related reporting or outcome links before removing their academic years.')
    files = dict(current.get('files', {}))
    uploads = {}
    for slot in SLOTS:
        upload = file_type(request.files.get(slot))
        existing = request.form.get(f'{slot}_existing', '')
        if upload and existing:
            raise CabinetError('Choose an upload or an existing Drive file for each attachment.')
        if existing:
            if existing in data.get('pending_trash', {}):
                raise CabinetError('This file is waiting to be moved to Drive trash.', 409)
            store.attachment(existing)
            files[slot] = existing
        if upload:
            uploads[slot] = upload
    bundle = {key: current[key] for key in ('folder', 'storage_year') if key in current}
    if uploads:
        storage_year = bundle.get('storage_year', year)
        year_folder = data['years'][storage_year]['folder']
        store.private_folder(year_folder, root['id'])
        if 'folder' not in bundle:
            folder = store.bundle_folder(
                year_folder, entry['title'], reservation(store, head, attempt, 'bundle-folder')
            )
            bundle = {'folder': folder, 'storage_year': year}
        store.private_folder(bundle['folder'], year_folder)
        for slot, upload in uploads.items():
            files[slot] = store.upload(bundle['folder'], slot, upload, reservation(store, head, attempt, slot))
    return {**entry, **bundle, 'years': years, 'files': files}


def edit_context(store, data, kind, year, head, attempt, entry, item, **kwargs):
    available_files = []
    if kind == 'documents':
        query = " and ".join(["'me' in owners", '(' + ' or '.join(
            f"mimeType = '{mime}'" for mime in sorted(set(FILE_TYPES.values()))
        ) + ')'])
        available_files = list(store.drive.list(query, 'id,name,mimeType,ownedByMe,trashed'))
        available_files = [row for row in available_files if row.get('ownedByMe')
                           and drive_id(row.get('id')) and row['id'] not in entry.get('files', {}).values()]
        entry = {**entry, 'years': entry.get('years', [year])}
    title = {'year': 'Edit academic year', 'documents': 'Add document' if item == 'new' else 'Edit document',
             'reports': 'Add reporting entry' if item == 'new' else 'Edit reporting entry',
             'outcome': 'Record financial aid outcome'}[kind]
    return form_context(data, kind, year, entry, head, attempt, title=title,
                        available_files=available_files, picker=picker_config() if kind == "documents" else None, **kwargs)


def picker_config():
    config = current_app.config
    key, project = config['GOOGLE_PICKER_API_KEY'], config['GOOGLE_CLOUD_PROJECT_NUMBER']
    if key and project and project.isascii() and project.isdigit():
        g.cabinet_picker = True
        return {'key': key, 'project': project}
    return None


@bp.post('/picker-token')
def picker_token():
    if not picker_config():
        abort(404)
    with sessions().lock:
        grant = g.cabinet_session.get('drive')
        if not grant or grant['until'] <= time.time():
            abort(401)
        return jsonify(access_token=grant['token'])


@bp.route('/year/<year>/<kind>/<item>', methods=['GET', 'POST'])
def edit(year, kind, item):
    if kind not in FIELDS or (kind in ('year', 'outcome') and item != 'details'):
        abort(404)
    if request.method == 'GET':
        store, _, head, data = loaded()
        year_or_404(data, year)
        entry = lookup(data, kind, year, item)
        return edit_context(store, data, kind, year, head, uuid4().hex, entry, item)
    with current_app.extensions['cabinet_write_lock']:
        store, root, head, data = loaded()
        year_or_404(data, year)
        current = lookup(data, kind, year, item)
        require_head(head)
        attempt = request.form.get('attempt')
        try:
            entry = values(kind)
            if kind == 'year':
                if not entry['name']:
                    raise CabinetError('Enter a display name.')
                current['name'] = entry['name']
            elif kind == 'documents':
                data['documents'][uuid4().hex if item == 'new' else item] = document_changes(
                    store, root, data, year, head, attempt, entry, current, item
                )
            else:
                entry.update(year=year, documents=selected_ids('documents', documents_for(data, year)),
                             updated=datetime.now(timezone.utc).isoformat(timespec='seconds'))
                if kind == 'outcome':
                    data['outcomes'][year] = entry
                else:
                    data['reports'][uuid4().hex if item == 'new' else item] = entry
        except CabinetError as error:
            draft = {**current, **{key: request.form.get(key, '')[:TEXT_LIMIT] for key in FIELDS[kind]}}
            if kind == 'documents':
                draft['years'] = request.form.getlist('years')
            elif kind in ('reports', 'outcome'):
                draft['documents'] = request.form.getlist('documents')
            return edit_context(store, data, kind, year, head, attempt, draft, item,
                                error=str(error)), error.status
        store.save(root, head, data)
    flash('Changes saved in Google Drive.')
    return redirect(cabinet_url(year), code=303)


@bp.route('/year/<year>/<kind>/<item>/remove/<slot>', methods=['GET', 'POST'])
def remove(year, kind, item, slot):
    if not ((kind == 'documents' and slot in SLOTS) or (kind == 'reports' and slot == 'entry')
            or (kind == 'outcome' and item == 'details' and slot == 'entry')):
        abort(404)
    with current_app.extensions['cabinet_write_lock']:
        store, root, head, data = loaded()
        year_or_404(data, year)
        entry = lookup(data, kind, year, item)
        if not entry or item == 'new' or (kind == 'documents' and slot not in entry['files']):
            abort(404)
        action = 'Remove from this bundle' if kind == 'documents' else 'Delete saved entry'
        if request.method == 'GET':
            can_trash = False
            if kind == 'documents':
                try:
                    can_trash = eligible_for_trash(store, root, data, entry, entry['files'][slot])
                except (CabinetError, google.GoogleError) as error:
                    if error.status not in (403, 404, 422):
                        raise
            return render_template('cabinet_confirm.html', title=action, year=year, head=head,
                                   message=('The source file stays in Google Drive.' if kind == 'documents'
                                            else 'Earlier cabinet revisions remain in Google Drive.'),
                                   can_trash=can_trash,
                                   linked_years=len(entry['years']) if kind == 'documents' else 0)
        require_head(head)
        if kind == 'documents':
            if request.form.get('operation') == 'trash':
                file_id = entry['files'][slot]
                if not eligible_for_trash(store, root, data, entry, file_id):
                    raise CabinetError('Only an unshared upload used by this bundle alone can be moved to Drive trash.', 409)
                del entry['files'][slot]
                data.setdefault('pending_trash', {})[file_id] = item
                store.save(root, head, data)
                return finish_trash(store, root, file_id, year)
            del entry['files'][slot]
        elif kind == 'outcome':
            del data['outcomes'][year]
        else:
            del data['reports'][item]
        store.save(root, head, data)
    flash('Attachment removed.' if kind == 'documents' else 'Entry deleted from your current records.')
    return redirect(cabinet_url(year), code=303)


def eligible_for_trash(store, root, data, entry, file_id):
    references = sum(value == file_id for doc in data['documents'].values() for value in doc['files'].values())
    return references == 1 and store.trash_candidate(root, data, entry, file_id)


def finish_trash(store, root, file_id, year):
    head, data = store.head(root)
    pending = data.get('pending_trash', {})
    entry = data['documents'].get(pending.get(file_id))
    if not entry:
        abort(404)
    try:
        if not store.trash_candidate(root, data, entry, file_id):
            raise CabinetError('This upload is no longer eligible to move to Drive trash.', 409)
        store.drive.trash(file_id)
        del pending[file_id]
        store.save(root, head, data)
    except (CabinetError, google.GoogleError) as error:
        if error.status == 401:
            raise
        return page(error='The attachment was removed from the bundle. The move to Drive trash could not be '
                          'confirmed. Open My Records to retry or check the file in Drive.'), 409
    flash('Attachment removed and moved to Google Drive trash.')
    return redirect(cabinet_url(year), code=303)


@bp.post('/trash/<file_id>')
def retry_trash(file_id):
    with current_app.extensions['cabinet_write_lock']:
        store, root, head, _ = loaded()
        require_head(head)
        return finish_trash(store, root, file_id, None)


@bp.get('/year/<year>/document/<item>')
def document(year, item):
    _, _, _, data = loaded()
    entry = documents_for(data, year).get(item)
    if not entry:
        abort(404)
    return render_template('cabinet_document.html', title=entry['title'], entry=entry, year=year,
                           item=item, reports=reports_for(data, year))


@bp.get('/year/<year>/document/<item>/file/<slot>')
def open_file(year, item, slot):
    store, _, _, data = loaded()
    file_id = documents_for(data, year).get(item, {}).get('files', {}).get(slot)
    if not file_id or slot not in SLOTS:
        abort(404)
    metadata = store.attachment(file_id)
    if request.args.get('download') == '1':
        if not metadata.get('capabilities', {}).get('canDownload'):
            abort(404)
        return redirect(f'https://drive.google.com/uc?export=download&id={file_id}')
    return redirect(f'https://drive.google.com/file/d/{file_id}/view')


def compare_rows(before, after, fields):
    def grouped(entries):
        result = defaultdict(list)
        for row in entries.values():
            result[row['title'].casefold()].append(row)
        return result

    left, right = grouped(before), grouped(after)
    for key in sorted(left.keys() | right.keys()):
        old, new = left[key], right[key]
        status = ('Missing from newer year' if not new else 'New in newer year' if not old else
                  'Changed' if [[row[key] for key in fields] for row in old]
                  != [[row[key] for key in fields] for row in new] else '')
        yield old, new, status


@bp.get('/year/<year>/compare')
def compare(year):
    _, _, _, data = loaded()
    newer = year_or_404(data, year)
    previous = next((key for key, row in ordered_years(data) if row['start'] < newer['start']), None)
    if not previous:
        abort(404)
    return render_template('cabinet_compare.html', title='Compare academic years', year=year, newer=newer,
                           older=data['years'][previous], sections=[
                               ('Document bundles', FIELDS['documents'], list(compare_rows(
                                   documents_for(data, previous), documents_for(data, year),
                                   (*FIELDS['documents'], 'files')))),
                               ('Reporting history', FIELDS['reports'], list(compare_rows(
                                   reports_for(data, previous), reports_for(data, year), FIELDS['reports']))),
                               ('Financial aid outcome', FIELDS['outcome'], [(
                                   [data['outcomes'][previous]] if previous in data['outcomes'] else [],
                                   [data['outcomes'][year]] if year in data['outcomes'] else [],
                                   'Missing from newer year' if previous in data['outcomes']
                                   and year not in data['outcomes'] else '',
                               )]),
                           ])
