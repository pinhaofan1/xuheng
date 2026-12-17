"""Transactional cast identity changes with an undo record for current data."""
from collections import Counter, defaultdict
import json
from uuid import uuid4

from application.audit.evidence_models import text_hash
from application.audit.services.evidence_review_service import ReviewConflict, ReviewNotFound
from infrastructure.persistence.database.fact_store import FactStore


_DIRECT = {
    'triples': ('subject_entity_id','object_entity_id'),
    'story_nodes': ('pov_character_id',),

    'unified_props': ('holder_character_id',),
    'prop_events': ('actor_character_id','from_holder_id','to_holder_id'),
}
_LISTS = {'causal_edges': 'involved_characters', 'narrative_debts': 'involved_entities'}
_ROSTER = ('unified_characters',)
_MEMORY_KEY = ('memory_type','source','chapter_number','text_span')
_METADATA = {'id','novel_id','character_id','entity_id','created_at','updated_at'}
_EMPTY = (None,'','[]','{}','NORMAL',0)


class IdentityConflict(ReviewConflict):
    def __init__(self, message, changed=()):
        super().__init__(message)
        self.changed = list(changed)


def _digest(value):
    return text_hash(json.dumps(value, sort_keys=True, ensure_ascii=False))


def _sequence(value):
    try:
        result = json.loads(value or '[]')
    except (TypeError, ValueError):
        return []
    return result if isinstance(result, list) else []


def _unique(items):
    return list(dict.fromkeys(items))


class _Changes:
    """Capture row images using table primary keys, never replace a parent row."""
    def __init__(self, conn):
        self.conn = conn
        self.items = []
        self.keys = {}

    def primary(self, table):
        if table not in self.keys:
            self.keys[table] = [r['name'] for r in sorted(self.conn.execute(f'PRAGMA table_info({table})'),
                                                        key=lambda row: row['pk']) if r['pk']]
        return self.keys[table]

    def write(self, table, before, after):
        if before == after:
            return
        keys = self.primary(table)
        row = before if before is not None else after
        where = ' AND '.join(f'{key}=?' for key in keys)
        args = tuple(row[key] for key in keys)
        current = self.conn.execute(f'SELECT * FROM {table} WHERE {where}', args).fetchone()
        if (dict(current) if current else None) != before:
            raise IdentityConflict('当前数据已变化，请刷新后重新选择', [table])
        if after is None:
            self.conn.execute(f'DELETE FROM {table} WHERE {where}', args)
        elif before is None:
            names = ','.join(after)
            marks = ','.join('?' for _ in after)
            self.conn.execute(f'INSERT INTO {table} ({names}) VALUES ({marks})', tuple(after.values()))
        else:
            if any(before[key] != after[key] for key in keys):
                raise ValueError('人物变更不能直接改写行主键')
            changed = [key for key in after if before[key] != after[key]]
            values = ','.join(f'{key}=?' for key in changed)
            self.conn.execute(f'UPDATE {table} SET {values} WHERE {where}', (*(after[key] for key in changed), *args))
        if after is not None:
            after = dict(self.conn.execute(f'SELECT * FROM {table} WHERE {where}', args).fetchone())
        self.items.append([table,before,after])


class CharacterIdentityStore:
    def __init__(self, db):
        self.db = db
        self.storage = FactStore(db)

    @staticmethod
    def _rows(conn, table, condition, params):
        return [dict(row) for row in conn.execute(f'SELECT * FROM {table} WHERE {condition}', params)]

    @classmethod
    def roster(cls, conn, novel_id):
        if not conn.execute('SELECT 1 FROM novels WHERE id=?', (novel_id,)).fetchone():
            raise ReviewNotFound('未找到作品')
        rows = {}
        for table in reversed(_ROSTER):
            rows.update({r['id']: r for r in cls._rows(conn, table, 'novel_id=?', (novel_id,))})
        aliases = defaultdict(list)
        for r in cls._rows(conn, 'xh_character_aliases', 'novel_id=?', (novel_id,)):
            aliases[r['character_id']].append(r['alias'])
        for r in cls._rows(conn, 'narrative_entities', "novel_id=? AND entity_type='character'", (novel_id,)):
            aliases[r['id']].extend(a for a in _sequence(r['aliases_json']) if isinstance(a, str) and a)
        return {identifier: {'id': identifier, 'name': r['name'], 'role': r.get('role',''),
                             'description': r['description'], 'aliases': sorted(set(aliases[identifier])-{r['name']})}
                for identifier, r in rows.items()}

    @staticmethod
    def linked_profile(person, profiles):
        legacy = 'bible-'+text_hash(person['id'])[:20]
        return next((p for p in profiles if p['character_id']==person['id']), None) or next(
            (p for p in profiles if p['character_id'] is None and p['id']==legacy), None)

    def get(self, novel_id):
        with self.storage.transaction() as conn:
            people = self.roster(conn, novel_id)
            history = conn.execute("""SELECT request_id,kind,source_id,target_id,undone_by,created_at
                FROM xh_character_operations WHERE novel_id=? ORDER BY rowid DESC LIMIT 30""", (novel_id,))
            return {'characters': sorted(people.values(), key=lambda r: (r['name'],r['id'])),
                    'history': [dict(row) for row in history]}

    def _snapshot(self, conn, novel_id, source_id, target_id=None, extra_names=()):
        people = self.roster(conn, novel_id)
        ids = tuple(dict.fromkeys((source_id,target_id or source_id)))
        marks = ','.join('?' for _ in ids)
        selected = [people[i] for i in ids if i in people]
        counts = Counter(name for p in people.values() for name in set([p['name'],*p['aliases']]))
        labels = {name for p in selected for name in (p['name'],*p['aliases']) if counts[name] == 1}
        labels.update(name for name in extra_names if counts[name] == 0)
        values = set(ids)|labels
        out = {}
        for table, columns in {**_DIRECT, **{t: ('id',) for t in (*_ROSTER,'narrative_entities')},
                               'xh_character_aliases': ('character_id',), 'xh_character_redirects': ('old_id','current_id'),
                               'character_states': ('character_id',), 'story_characters': ('character_id',),
                               'memory_atoms': ('entity_id',), 'memory_projections': ('entity_id',)}.items():
            terms = ' OR '.join(f'{column} IN ({marks})' for column in columns)
            out[table] = self._rows(conn, table, f'novel_id=? AND ({terms})', (novel_id,*(ids*len(columns))))
        for row in self._rows(conn,'triples','novel_id=? AND (subject_entity_id IS NULL OR object_entity_id IS NULL)',(novel_id,)):
            if row not in out['triples'] and any(
                row[side+'_entity_id'] is None and row[side] in labels for side in ('subject','object')
            ):
                out['triples'].append(row)
        for table, parent in [('unified_character_relationships','unified_characters')]:
            rows = self._rows(conn, table, f'character_id IN (SELECT id FROM {parent} WHERE novel_id=?)', (novel_id,))
            out[table] = [r for r in rows if r['character_id'] in ids or r['target_id'] in ids
                          or (not r['target_id'] and r['target_name'] in labels)]
        for table, column in _LISTS.items():
            out[table] = [row for row in self._rows(conn,table,'novel_id=?',(novel_id,))
                          if any(isinstance(item,str) and item in values for item in _sequence(row[column]))]
        out['chapter_elements'] = self._rows(conn,'chapter_elements', f"""element_type='character' AND element_id IN ({marks})
            AND chapter_id IN (SELECT id FROM story_nodes WHERE novel_id=?)""", (*ids,novel_id))
        profiles = self._rows(conn, 'xh_rule_profiles','novel_id=?',(novel_id,))
        out['xh_rule_profiles'] = [p for person in selected if (p:=self.linked_profile(person, profiles))]
        profile_ids = {p['id'] for p in out['xh_rule_profiles']}
        for table in ('xh_rule_terms','xh_rule_facts','xh_fact_candidates'):
            out[table] = [r for r in self._rows(conn,table,'novel_id=?',(novel_id,)) if r['profile_id'] in profile_ids]
        out['xh_rule_profile_redirects'] = [r for r in self._rows(conn,'xh_rule_profile_redirects','novel_id=?',(novel_id,))
                                           if r['current_id'] in profile_ids or r['old_id'] in profile_ids]
        atom_ids = {r['id'] for r in out['memory_atoms']}
        out['memory_atom_links'] = [r for r in self._rows(conn,'memory_atom_links','novel_id=?',(novel_id,))
                                    if r['source_atom_id'] in atom_ids or r['target_atom_id'] in atom_ids]
        out['memory_calibration_actions'] = [r for r in self._rows(conn,'memory_calibration_actions','novel_id=?',(novel_id,))
                                             if r['atom_id'] in atom_ids]
        return people, counts, out

    @staticmethod
    def fingerprint(people, counts, rows, ids, extra_names=()):
        names = set(extra_names)
        for person_id in ids:
            if person_id in people:
                person = people[person_id]
                names.update([person['name'],*person['aliases']])
        return {**{table:_digest(sorted(_digest(row) for row in group)) for table,group in rows.items()},
                'names': _digest({name:counts[name] for name in names})}

    @staticmethod
    def _pair(rows, key, source, target):
        return next((r for r in rows if r[key]==source), None), next((r for r in rows if r[key]==target), None)

    def _conflicts(self, rows, source_id, target_id):
        conflicts = []
        for table, key in [(t,'id') for t in _ROSTER]+[('character_states','character_id'),('story_characters','character_id')]:
            source, target = self._pair(rows[table],key,source_id,target_id)
            if not source or not target:
                continue
            for field in source.keys()-_METADATA-{'name','character_name'}:
                if source[field]!=target[field] and source[field] not in _EMPTY and target[field] not in _EMPTY:
                    conflicts.append({'field':f'{table}.{field}', 'source':source[field], 'target':target[field]})
        atoms = {tuple(r[k] for k in _MEMORY_KEY):r for r in rows['memory_atoms'] if r['entity_id']==target_id}
        for row in rows['memory_atoms']:
            other = atoms.get(tuple(row[k] for k in _MEMORY_KEY))
            if row['entity_id']==source_id and other:
                conflicts.append({'field':'memory_atoms.'+row['id'], 'source':row['payload_json'], 'target':other['payload_json']})
        if len(rows['xh_rule_profiles']) == 2:
            source, target = rows['xh_rule_profiles']
            for category in ('allowed_magic','forbidden_actions'):
                before = [sorted(r['value'] for r in rows['xh_rule_terms'] if r['profile_id']==p['id'] and r['category']==category)
                          for p in (source,target)]
                if all(before) and before[0]!=before[1]:
                    conflicts.append({'field':'review.'+category,'source':before[0],'target':before[1]})
        return sorted(conflicts, key=lambda c:c['field'])

    def preview(self, novel_id, source_id, target_id=None, name=None):
        with self.storage.transaction() as conn:
            return self._preview(conn, novel_id, source_id, target_id, name)[0]

    def _preview(self, conn, novel_id, source_id, target_id=None, name=None):
        if source_id == target_id:
            raise ValueError('请选择两个不同的同作品人物')
        extra = (name,) if name else ()
        people, counts, rows = self._snapshot(conn, novel_id, source_id, target_id, extra)
        if source_id not in people or (target_id and target_id not in people):
            raise ReviewNotFound('未找到该作品的人物，请刷新后选择')
        ids = [source_id,target_id]
        state = self.fingerprint(people,counts,rows,ids,extra)
        revision = _digest([ids,extra,state])
        return {'revision':revision, 'source':people[source_id], 'target':people.get(target_id),
                'impact':{table:len(group) for table,group in rows.items() if group},
                'conflicts':self._conflicts(rows,source_id,target_id) if target_id else []}, (people,counts,rows)

    def change(self, novel_id, source_id, request, *, merge=False):
        target_id = request.target_id if merge else None
        name = None if merge else request.name
        kind = 'merge' if merge else 'rename'
        payload = _digest([kind,source_id,request.model_dump()])
        with self.storage.transaction(write=True) as conn:
            receipt = self._receipt(conn, novel_id, request.request_id, payload)
            if receipt:
                return receipt
            preview,(people,counts,rows) = self._preview(conn,novel_id,source_id,target_id,name)
            if preview['revision'] != request.revision:
                raise IdentityConflict('人物或引用已变化，请重新预览后核对选择')
            choices = request.choices if merge else {}
            if set(choices) != {item['field'] for item in preview['conflicts']}:
                raise ValueError('请为预览中的每个冲突明确选择保留来源或目标')
            actor = people[source_id]
            survivor = people[target_id] if merge else actor
            new_name = survivor['name'] if merge else request.name
            aliases = _unique([*survivor['aliases'],*actor['aliases'],actor['name']] if merge else request.aliases)
            aliases = [alias for alias in aliases if alias!=new_name]
            if len(aliases)>12:
                raise ValueError('合并后的别名超过 12 项，请先精简人物别名')
            changes = _Changes(conn)
            self._update_current(changes, rows, people, counts, novel_id, source_id, survivor['id'], new_name, aliases, choices, merge)
            after_people,after_counts,after_rows = self._snapshot(conn,novel_id,source_id,target_id)
            footprint = self.fingerprint(after_people,after_counts,after_rows,[source_id,target_id])
            self._record(conn,novel_id,request.request_id,kind,source_id,target_id,payload,changes.items,footprint)
            return {'operation_id':request.request_id,'kind':kind,'source_id':source_id,'target_id':target_id}

    def undo(self, novel_id, operation_id):
        from infrastructure.persistence.database.evidence_review_store import EvidenceReviewStore
        with self.storage.transaction(write=True) as conn:
            operation = conn.execute("SELECT * FROM xh_character_operations WHERE novel_id=? AND request_id=?",
                                     (novel_id, operation_id)).fetchone()
            if not operation or operation["kind"] == "undo":
                raise ReviewNotFound("找不到可撤销的人物操作")
            if operation["undone_by"]:
                return {"operation_id": operation["undone_by"]}
            source, target = operation["source_id"], operation["target_id"]
            people, counts, rows = self._snapshot(conn, novel_id, source, target)
            actual = self.fingerprint(people, counts, rows, [source, target])
            expected = json.loads(operation["footprint_json"])
            changed = [key for key in expected if expected[key] != actual.get(key)]
            if changed:
                raise IdentityConflict("关联数据已有变化，无法安全撤销。请重新预览并选择：" + "、".join(changed), changed)
            changes = _Changes(conn)
            for table, before, after in reversed(json.loads(operation["changes_json"])):
                changes.write(table, after, before)
            if rows["xh_rule_profiles"]:
                rules = EvidenceReviewStore._read_rules(conn, novel_id)
                conn.execute("UPDATE xh_rule_sets SET revision=?,content_hash=? WHERE novel_id=?",
                             (uuid4().hex, rules.content_hash(), novel_id))
            request_id = uuid4().hex
            self._record(conn, novel_id, request_id, "undo", source, target, _digest(operation_id), changes.items, {})
            conn.execute("UPDATE xh_character_operations SET undone_by=? WHERE novel_id=? AND request_id=?",
                         (request_id, novel_id, operation_id))
            return {"operation_id": request_id}

    @staticmethod
    def _receipt(conn, novel_id, request_id, payload):
        row = conn.execute('SELECT * FROM xh_character_operations WHERE novel_id=? AND request_id=?',
                           (novel_id,request_id)).fetchone()
        if row:
            if row['request_json'] != payload:
                raise IdentityConflict('请求编号已用于另一项人物操作')
            return {'operation_id':request_id, **{key:row[key] for key in ('kind','source_id','target_id')}}

    @staticmethod
    def _record(conn, novel_id, request_id, kind, source_id, target_id, payload, changes, footprint):
        conn.execute("""INSERT INTO xh_character_operations(novel_id,request_id,kind,source_id,target_id,request_json,changes_json,footprint_json)
            VALUES (?,?,?,?,?,?,?,?)""",(novel_id,request_id,kind,source_id,target_id,payload,
            json.dumps(changes,ensure_ascii=False),json.dumps(footprint,ensure_ascii=False)))

    def _update_current(self, changes, rows, people, counts, novel, source, target, name, aliases, choices, merge):
        actor = people[source]
        unique = {n for n in (actor['name'], *actor['aliases']) if counts[n] == 1}
        for table, columns in _DIRECT.items():
            for row in rows[table]:
                updated = dict(row)
                for column in columns:
                    if row[column] == source:
                        updated[column] = target
                if table == 'triples':
                    for side in ('subject', 'object'):
                        key = side + '_entity_id'
                        if row[key] == source or (not row[key] and row[side] in unique):
                            updated.update({side: name, key: target})
                changes.write(table, row, updated)

        for row in rows['unified_character_relationships']:
            updated = dict(row)
            if row['character_id'] == source:
                updated['character_id'] = target
            if row['target_id'] == source or (not row['target_id'] and row['target_name'] in unique):
                updated.update(target_id=target, target_name=name)
            if merge and updated['character_id'] == updated['target_id'] and row['character_id'] != row['target_id']:
                updated = None
            changes.write('unified_character_relationships', row, updated)
        for table, column in _LISTS.items():
            for row in rows[table]:
                values = _sequence(row[column])
                updated = [target if v == source else name if isinstance(v, str) and v in unique else v for v in values]
                if values != updated:
                    changes.write(table, row, {**row, column: json.dumps(updated, ensure_ascii=False)})
        for row in rows['chapter_elements']:
            if merge and row['element_id'] == source:
                duplicate = any(r['element_id'] == target and r['chapter_id'] == row['chapter_id']
                                and r['relation_type'] == row['relation_type'] for r in rows['chapter_elements'])
                changes.write('chapter_elements', row, None if duplicate else {**row, 'element_id': target})

        for row in rows['xh_character_aliases']:
            changes.write('xh_character_aliases', row, None)
        for alias in aliases:
            changes.write('xh_character_aliases', None, dict(novel_id=novel, character_id=target, alias=alias))
        self._sync_rules(changes, rows, novel, target, name, aliases, choices)
        for table, key in [('character_states','character_id'), ('story_characters','character_id'),
                           ('unified_characters','id')]:
            old, kept = self._pair(rows[table], key, source, target)
            if not old and not kept:
                continue
            updated = dict(kept or old)
            updated[key] = target
            if table == 'unified_characters':
                updated['name'] = name
            if table == 'story_characters':
                updated['character_name'] = name
            if merge and old:
                for field in old.keys() - _METADATA - {'name','character_name'}:
                    if updated[field] in _EMPTY or choices.get(f'{table}.{field}') == 'source':
                        updated[field] = old[field]
                changes.write(table, old, None)
            changes.write(table, kept, updated)

        if merge:
            for row in rows['xh_character_redirects']:
                if row['current_id'] == source:
                    changes.write('xh_character_redirects', row, {**row, 'current_id': target})
            changes.write('xh_character_redirects', None, dict(novel_id=novel, old_id=source, current_id=target))
            self._move_memory(changes, rows, source, target, choices)
        old, kept = self._pair(rows['narrative_entities'], 'id', source, target)
        if old or kept:
            if merge and old:
                changes.write('narrative_entities', old, None)
            changes.write('narrative_entities', kept, {**(kept or old), 'id': target,
                          'canonical_name': name, 'aliases_json': json.dumps(aliases, ensure_ascii=False)})

    @staticmethod
    def _move_memory(changes, rows, source, target, choices):
        retained = {tuple(r[k] for k in _MEMORY_KEY):r for r in rows['memory_atoms'] if r['entity_id']==target}
        redirects = {}
        for atom in rows['memory_atoms']:
            if atom['entity_id'] != source:
                continue
            other = retained.get(tuple(atom[k] for k in _MEMORY_KEY))
            if not other:
                changes.write('memory_atoms', atom, {**atom, 'entity_id': target})
                continue
            redirects[atom['id']] = other['id']
            if choices['memory_atoms.' + atom['id']] == 'source':
                changes.write('memory_atoms', other, {**atom, 'id': other['id'], 'entity_id': target})
            changes.write('memory_atoms', atom, None)
        for table, fields in [('memory_atom_links', ('source_atom_id','target_atom_id')),
                              ('memory_calibration_actions', ('atom_id',))]:
            for row in rows[table]:
                remap = {k: redirects.get(row[k], row[k]) for k in fields}
                changes.write(table, row, {**row, **remap})
        for row in rows['memory_projections']:
            changes.write('memory_projections', row, None)

    @staticmethod
    def _sync_rules(changes, rows, novel, target, name, aliases, choices):
        from infrastructure.persistence.database.evidence_review_store import EvidenceReviewStore
        profiles = rows['xh_rule_profiles']
        if not profiles:
            return
        retained = profiles[-1]
        key = retained['id']
        for fact in rows['xh_fact_candidates']:
            if fact['profile_id'] != key:
                changes.write('xh_fact_candidates', fact, {**fact, 'profile_id': key, 'version': fact['version']+1})
        for table in ('xh_rule_terms', 'xh_rule_facts'):
            for row in rows[table]:
                changes.write(table, row, None)
        if len(profiles) == 2:
            removed = profiles[0]
            changes.write('xh_rule_profiles', removed, None)
            for row in rows['xh_rule_profile_redirects']:
                if row['current_id'] == removed['id']:
                    changes.write('xh_rule_profile_redirects', row, {**row, 'current_id': key})
            changes.write('xh_rule_profile_redirects', None, dict(novel_id=novel, old_id=removed['id'], current_id=key))
        changes.write('xh_rule_profiles', retained, {**retained, 'name': name, 'character_id': target})
        for category in ('aliases','allowed_magic','forbidden_actions'):
            choice = choices.get('review.'+category)
            selected = profiles[0] if choice == 'source' else retained
            terms = [r['value'] for r in rows['xh_rule_terms'] if r['category']==category
                     and (not choice or r['profile_id']==selected['id'])]
            if category == 'aliases':
                terms = [a for a in (*terms, *aliases) if a != name]
            for value in _unique(terms):
                changes.write('xh_rule_terms', None, dict(novel_id=novel,profile_id=key,category=category,value=value))
        facts = _unique(r['text'] for r in sorted(rows['xh_rule_facts'], key=lambda r:r['position']))
        for i, fact in enumerate(facts):
            changes.write('xh_rule_facts', None, dict(novel_id=novel,profile_id=key,position=i,text=fact))
        rules = EvidenceReviewStore._read_rules(changes.conn, novel)
        changes.conn.execute('UPDATE xh_rule_sets SET revision=?,content_hash=? WHERE novel_id=?',
                             (uuid4().hex, rules.content_hash(), novel))
