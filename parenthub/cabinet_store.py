"""Validated Drive storage for a cabinet. Snapshots are append-only."""

import hashlib
import json
import re
import unicodedata
from datetime import date, datetime

from .google_api import FOLDER, GoogleError

FILE_TYPES = {'pdf': 'application/pdf', 'png': 'image/png', 'jpg': 'image/jpeg', 'jpeg': 'image/jpeg'}
SLOTS = {'original': 'Original', 'translation': 'English translation'}
DOCUMENT = {'title': 'Document name', 'kind': 'Document type', 'country': 'Country',
            'language': 'Original language', 'period': 'Reporting period',
            'issuer': 'Issuing organization', 'notes': 'Notes'}
REPORT = {'title': 'Original financial term', 'country': 'Country', 'language': 'Original language',
          'meaning': 'English reference meaning', 'form': 'Application or form name',
          'field': 'Exact question or field label', 'category': 'Category or answer used',
          'notes': 'Why you reported it this way', 'clarification': 'Clarification received',
          'source': 'Source of clarification', 'date': 'Clarification date'}
OUTCOME = {'status': 'Application status', 'date': 'Decision date', 'title': 'Package reference or title',
           'funding': 'Funding summary', 'notes': 'Outcome notes'}
FIELDS = {'documents': DOCUMENT, 'reports': REPORT, 'outcome': OUTCOME, 'year': {'name': 'Display name'}}
LIST_FIELDS = 'id,mimeType,ownedByMe,shared,trashed,parents,appProperties'
FILE_FIELDS = 'id,mimeType,ownedByMe,trashed,capabilities(canDownload)'
TEXT_LIMIT = 2000
UPLOAD_LIMIT = 4 * 1024 * 1024


class CabinetError(Exception):
    def __init__(self, message, status=422):
        super().__init__(message)
        self.status = status


def drive_id(value):
    return isinstance(value, str) and bool(re.fullmatch(r'[a-zA-Z0-9_-]{5,160}', value))


def record_id(value):
    return isinstance(value, str) and bool(re.fullmatch(r'[0-9a-f]{32}', value))


def require(condition):
    if not condition:
        raise ValueError


def fields_valid(row, fields):
    for key in fields:
        value = row[key]
        require(isinstance(value, str) and len(value) <= TEXT_LIMIT)
        if key == 'date' and value:
            require(date.fromisoformat(value).isoformat() == value)


def validate(data, owner):
    try:
        require(type(data['version']) is int and data['version'] == 1)
        require(data['owner'] == owner and drive_id(data['next']))
        years = data['years']
        require(isinstance(years, dict))
        seen = set()
        for year_id, year in years.items():
            require(record_id(year_id) and drive_id(year['folder']))
            require(type(year['start']) is int and 1900 <= year['start'] <= 2200 and year['start'] not in seen)
            seen.add(year['start'])
            fields_valid(year, ('name',))
            require(bool(year['name']))
        documents = data['documents']
        require(isinstance(documents, dict))
        pending = data.get('pending_trash', {})
        require(isinstance(pending, dict))
        require(all(drive_id(file) and doc in documents for file, doc in pending.items()))
        for doc_id, doc in documents.items():
            require(record_id(doc_id))
            fields_valid(doc, DOCUMENT)
            require(bool(doc['title']) and isinstance(doc['years'], list) and bool(doc['years']))
            require(set(doc['years']) <= years.keys() and len(set(doc['years'])) == len(doc['years']))
            require(isinstance(doc['files'], dict) and doc['files'].keys() <= SLOTS.keys())
            require(all(drive_id(value) for value in doc['files'].values()))
            require(not pending.keys() & set(doc['files'].values()))
            if 'folder' in doc or 'storage_year' in doc:
                require(drive_id(doc['folder']) and doc['storage_year'] in years)
        for collection in ('reports', 'outcomes'):
            require(isinstance(data[collection], dict))
            for item_id, row in data[collection].items():
                fields_valid(row, REPORT if collection == 'reports' else OUTCOME)
                require(row['year'] in years)
                if collection == 'reports':
                    require(record_id(item_id) and bool(row['title']))
                else:
                    require(item_id == row['year'])
                require(isinstance(row['documents'], list) and set(row['documents']) <= documents.keys())
                require(len(set(row['documents'])) == len(row['documents']))
                require(all(row['year'] in documents[key]['years'] for key in row['documents']))
                require(bool(datetime.fromisoformat(row['updated']).tzinfo))
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
        raise CabinetError('Cabinet metadata is damaged or uses an unsupported format. Your Drive files are unchanged.') from None
    return data


def file_type(file):
    if not file or not file.filename:
        return None
    content = file.read(UPLOAD_LIMIT + 1)
    if len(content) > UPLOAD_LIMIT:
        raise CabinetError('Each file must be 4 MB or smaller.', 413)
    extension = file.filename.rsplit('.', 1)[-1].lower()
    valid = (extension == 'pdf' and content.startswith(b'%PDF-') and b'%%EOF' in content[-2048:]
             or extension == 'png' and content.startswith(b'\x89PNG\r\n\x1a\n')
             or extension in {'jpg', 'jpeg'} and content.startswith(b'\xff\xd8\xff')
             and content.endswith(b'\xff\xd9'))
    if not valid:
        raise CabinetError('Choose a PDF, PNG, or JPEG file whose contents match its extension.')
    return extension, FILE_TYPES[extension], content


class Store:
    def __init__(self, drive, subject):
        self.drive = drive
        self.owner = hashlib.sha256(subject.encode()).hexdigest()

    def root(self):
        roots = list(self.drive.list(
            f"'root' in parents and 'me' in owners and appProperties has {{ key='phOwner' and value='{self.owner}' }}",
            LIST_FIELDS,
        ))
        if not roots:
            return None
        if len(roots) != 1:
            raise CabinetError('More than one Parent Hub folder was found. Keep your files and resolve the duplicate in Drive.', 409)
        root = roots[0]
        if (not drive_id(root.get('id')) or not root.get('ownedByMe') or root.get('shared')
                or root.get('mimeType') != FOLDER or root.get('appProperties', {}).get('phOwner') != self.owner
                or not drive_id(root.get('appProperties', {}).get('phManifest'))):
            raise CabinetError('The Parent Hub folder is shared or invalid. Check it in Google Drive.')
        return root

    def initialize(self, reservations):
        root_id, first_id, next_id = reservations
        existing = self.root()
        if existing and existing['id'] != root_id:
            raise CabinetError('A cabinet folder already exists. Open your records to continue.', 409)
        self.create_once({'id': root_id, 'name': 'Parent Hub', 'mimeType': FOLDER,
                          'appProperties': {'phOwner': self.owner, 'phManifest': first_id}})
        data = {'version': 1, 'owner': self.owner, 'next': next_id, 'years': {},
                'documents': {}, 'reports': {}, 'outcomes': {}}
        try:
            self.write(root_id, first_id, '', data)
        except GoogleError as error:
            if error.status != 409:
                raise
            if validate(self.drive.read(first_id), self.owner) != data:
                raise CabinetError('The existing cabinet manifest does not match this setup attempt.', 409) from None

    def head(self, root):
        root_id = root['id']
        first = root['appProperties']['phManifest']
        snapshots = {}
        for row in self.drive.list(
            f"'{root_id}' in parents and appProperties has {{ key='phSnapshot' and value='1' }}",
            LIST_FIELDS, include_trash=True,
        ):
            props = row.get('appProperties', {})
            previous = props.get('phPrev', '')
            if (not drive_id(row.get('id')) or not row.get('ownedByMe') or row.get('shared') or row.get('trashed')
                    or row.get('mimeType') != 'application/json' or row.get('parents') != [root_id]
                    or (previous and not drive_id(previous)) or previous in snapshots):
                raise CabinetError('Cabinet history is inconsistent. Open Google Drive to review your files.', 409)
            snapshots[previous] = row['id']
        current = snapshots.pop('', None)
        if current != first:
            raise CabinetError('The cabinet manifest is missing. Check the Parent Hub folder and Drive trash.', 409)
        while current in snapshots:
            current = snapshots.pop(current)
        if snapshots:
            raise CabinetError('A cabinet revision is missing. Check the Parent Hub folder and Drive trash.', 409)
        return current, validate(self.drive.read(current), self.owner)

    def write(self, root_id, file_id, previous, data):
        validate(data, self.owner)
        media = json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode()
        if len(media) > 1024 * 1024:
            raise CabinetError('This cabinet has reached its metadata size limit.', 413)
        self.drive.create({
            'id': file_id, 'name': 'manifest.json' if not previous else f'records-{file_id}.json',
            'parents': [root_id], 'mimeType': 'application/json',
            'appProperties': {'phSnapshot': '1', **({'phPrev': previous} if previous else {})},
        }, media, 'application/json')

    def save(self, root, head, data):
        target = data['next']
        data['next'] = self.drive.reserve()
        self.write(root['id'], target, head, data)

    def year_folder(self, root_id, start, reserved):
        return self.create_once({'id': reserved, 'name': f'AY {start}–{start + 1}',
                                 'parents': [root_id], 'mimeType': FOLDER})

    def bundle_folder(self, year_folder, title, reserved):
        name = ''.join(char for char in title if char not in '/\\'
                       and not unicodedata.category(char).startswith('C')).strip('. ')[:120]
        return self.create_once({'id': reserved, 'name': name or 'Document bundle',
                                 'parents': [year_folder], 'mimeType': FOLDER})

    def private_folder(self, folder, parent):
        item = self.drive.get(folder, LIST_FIELDS)
        if (item.get('id') != folder or not item.get('ownedByMe') or item.get('shared')
                or item.get('trashed') or item.get('mimeType') != FOLDER or item.get('parents') != [parent]):
            raise CabinetError('A cabinet folder is unavailable or shared. Check it in Google Drive.')

    def upload(self, folder, slot, file, reserved):
        extension, mime, body = file
        return self.create_once({'id': reserved, 'name': f'{SLOTS[slot]}.{extension}',
                                 'parents': [folder], 'mimeType': mime,
                                 'appProperties': {'phDigest': hashlib.sha256(body).hexdigest()}}, body, mime)

    def create_once(self, metadata, media=None, content_type=None):
        try:
            self.drive.create(metadata, media, content_type)
        except GoogleError as error:
            if error.status != 409:
                raise
            existing = self.drive.get(metadata['id'], LIST_FIELDS + ',name')
            if (not existing.get('ownedByMe') or existing.get('trashed') or existing.get('shared')
                    or any(existing.get(key) != value for key, value in metadata.items())):
                raise CabinetError('This upload attempt changed. Reload the form and try again.', 409) from None
        return metadata['id']

    def attachment(self, file_id):
        if not drive_id(file_id):
            raise CabinetError('Select an available Drive file.')
        try:
            item = self.drive.get(file_id, FILE_FIELDS)
        except GoogleError as error:
            if error.status == 404:
                raise CabinetError('This file is unavailable in your Google Drive.', 404) from None
            raise
        if (item.get('id') != file_id or not item.get('ownedByMe') or item.get('trashed')
                or item.get('mimeType') not in FILE_TYPES.values()):
            raise CabinetError('This file is unavailable in your Google Drive.', 404)
        return item

    def trash_candidate(self, root, data, entry, file_id):
        if 'folder' not in entry:
            return False
        year_folder = data['years'][entry['storage_year']]['folder']
        self.private_folder(year_folder, root['id'])
        self.private_folder(entry['folder'], year_folder)
        item = self.drive.get(file_id, LIST_FIELDS + ',capabilities(canTrash)')
        digest = item.get('appProperties', {}).get('phDigest', '')
        return (item.get('id') == file_id and item.get('ownedByMe') and not item.get('shared')
                and item.get('parents') == [entry['folder']] and item.get('mimeType') in FILE_TYPES.values()
                and re.fullmatch(r'[a-f0-9]{64}', digest) is not None
                and (item.get('trashed') or item.get('capabilities', {}).get('canTrash')))
