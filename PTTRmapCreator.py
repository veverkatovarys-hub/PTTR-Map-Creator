"""Paint the Town Red - Level Generator.

Run:       python generator_mapy.py
Requires:  python -m pip install lz4

Base map       = a level containing enemies, weapons and props (NewLevel490.lev).
Prison sample  = a level with prison furniture and doors (VezeniVzor.lev).
"""
import json
import math
import os
import random
import struct
import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import lz4.block

# ---------- reading and writing .NET BinaryFormatter ----------
PRIM={1:'?',2:'B',7:'h',8:'i',9:'q',10:'b',11:'f',12:'q',13:'q',14:'H',15:'I',16:'Q',6:'d'}
class R:
    def __init__(s,d,p=0): s.d,s.p=d,p
    def get(s,f):
        v=struct.unpack_from('<'+f,s.d,s.p)[0];s.p+=struct.calcsize(f);return v
    def string(s):
        n=sh=0
        while True:
            b=s.get('B');n|=(b&127)<<sh;sh+=7
            if b<128:break
        v=s.d[s.p:s.p+n].decode();s.p+=n;return v
def parse(r):
    recs=[];classes={};libs={}
    def typed(bt,info):
        if bt==0: return r.get(PRIM[info])
        return record()
    def classinfo():
        o=r.get('i');name=r.string();n=r.get('i');return o,name,[r.string() for _ in range(n)]
    def types(n):
        bts=[r.get('B') for _ in range(n)];out=[]
        for b in bts:
            if b in(0,7): out.append((b,r.get('B')))
            elif b==3: out.append((b,r.string()))
            elif b==4: out.append((b,(r.string(),r.get('i'))))
            else: out.append((b,None))
        return out
    def members(cls):
        vals=[];i=0;n=len(cls['names'])
        while i<n:
            bt,info=cls['types'][i]
            v=typed(bt,info);vals.append(v);i+=1
        return vals
    def items(n,bt,info):
        out=[];c=0
        while c<n:
            if bt==0: out.append(r.get(PRIM[info]));c+=1;continue
            v=record();out.append(v)
            c+=v['n'] if v['t'] in(13,14) else 1
        return out
    def record():
        t=r.get('B');x={'t':t}
        if t==0: x['v']=[r.get('i') for _ in range(4)]
        elif t==12: x['id']=r.get('i');x['name']=r.string()
        elif t in(4,5):
            o,name,names=classinfo();ty=types(len(names))
            x.update(id=o,name=name,names=names,types=ty)
            if t==5:x['lib']=r.get('i')
            classes[o]=x;x['vals']=members(x)
        elif t==1:
            x['id']=r.get('i');x['meta']=r.get('i');c=classes[x['meta']]
            x.update(name=c['name'],names=c['names'],types=c['types']);x['vals']=members(c)
        elif t==6: x['id']=r.get('i');x['v']=r.string()
        elif t==8: x['pt']=r.get('B');x['v']=r.get(PRIM[x['pt']])
        elif t==9: x['ref']=r.get('i')
        elif t in(10,11): pass
        elif t==13: x['n']=r.get('B')
        elif t==14: x['n']=r.get('i')
        elif t==15:
            x['id']=r.get('i');n=r.get('i');x['pt']=r.get('B');x['items']=items(n,0,x['pt'])
        elif t in(16,17):
            x['id']=r.get('i');n=r.get('i');x['items']=items(n,2,None)
        elif t==7:
            x['id']=r.get('i');x['kind']=r.get('B');rank=r.get('i')
            x['lens']=[r.get('i') for _ in range(rank)]
            x['lower']=[r.get('i') for _ in range(rank)] if x['kind']>=3 else []
            x['et']=types(1)[0];n=1
            for l in x['lens']:n*=l
            x['items']=items(n,*x['et'])
        else: raise ValueError('Unsupported file: unknown record %d at position %d.'%(t,r.p-1))
        return x
    while True:
        x=record();recs.append(x)
        if x['t']==11:return recs


class W:
    def __init__(s):
        s.b = bytearray()

    def put(s, f, v):
        s.b += struct.pack('<' + f, v)

    def string(s, v):
        data = v.encode()
        n = len(data)
        while n >= 128:
            s.b.append(n & 127 | 128)
            n >>= 7
        s.b.append(n)
        s.b += data


def write(w, x):
    t = x['t']
    w.put('B', t)

    def types(ty):
        for bt, _ in ty:
            w.put('B', bt)
        for bt, info in ty:
            if bt in (0, 7):
                w.put('B', info)
            elif bt == 3:
                w.string(info)
            elif bt == 4:
                w.string(info[0])
                w.put('i', info[1])

    def value(v, bt, info):
        if bt == 0:
            w.put(PRIM[info], v)
        else:
            write(w, v)

    if t == 0:
        for v in x['v']:
            w.put('i', v)
    elif t == 12:
        w.put('i', x['id'])
        w.string(x['name'])
    elif t in (1, 4, 5):
        w.put('i', x['id'])
        if t == 1:
            w.put('i', x['meta'])
        else:
            w.string(x['name'])
            w.put('i', len(x['names']))
            for n in x['names']:
                w.string(n)
            types(x['types'])
            if t == 5:
                w.put('i', x['lib'])
        for v, ty in zip(x['vals'], x['types']):
            value(v, *ty)
    elif t == 6:
        w.put('i', x['id'])
        w.string(x['v'])
    elif t == 8:
        w.put('B', x['pt'])
        w.put(PRIM[x['pt']], x['v'])
    elif t == 9:
        w.put('i', x['ref'])
    elif t == 13:
        w.put('B', x['n'])
    elif t == 14:
        w.put('i', x['n'])
    elif t == 15:
        w.put('i', x['id'])
        w.put('i', len(x['items']))
        w.put('B', x['pt'])
        for v in x['items']:
            w.put(PRIM[x['pt']], v)
    elif t in (16, 17):
        w.put('i', x['id'])
        w.put('i', sum(v['n'] if v['t'] in (13, 14) else 1 for v in x['items']))
        for v in x['items']:
            write(w, v)
    elif t == 7:
        w.put('i', x['id'])
        w.put('B', x['kind'])
        w.put('i', len(x['lens']))
        for v in x['lens'] + x['lower']:
            w.put('i', v)
        types([x['et']])
        for v in x['items']:
            value(v, *x['et'])


# ---------- level handling ----------
HEADER = b'\x00\x01\x00\x00\x00\xff\xff\xff\xff\x01\x00\x00\x00\x00\x00\x00\x00'


class Level:
    def __init__(self, path):
        data = Path(path).read_bytes()
        size = struct.unpack('<I', data[-4:])[0]
        raw = lz4.block.decompress(data[:-4], uncompressed_size=size)
        # raw = version, name, settings..., followed by the level itself
        r = R(raw, 1)
        self.name = r.string()
        start = raw.rindex(HEADER)
        self.version = raw[:1]
        self.middle = raw[r.p:start]
        reader = R(raw, start)
        self.records = parse(reader)
        if reader.p != len(raw):
            raise ValueError('Unknown data after the level. This file is not supported.')
        self.ids = {}
        self.last_id = 0
        for x in self.records:
            self._register(x)
        self.root = self.ids[self.records[0]['v'][0]]

    def _register(self, x):
        if not isinstance(x, dict):
            return
        if 'id' in x:
            # .NET treats IDs -5 and 5 as the same number, so track the absolute value
            self.last_id = max(self.last_id, abs(x['id']))
        if 'id' in x and x['t'] != 12:
            self.ids[x['id']] = x
        for v in x.get('vals', []) + x.get('items', []):
            self._register(v)

    def res(self, x):
        while x['t'] == 9:
            x = self.ids[x['ref']]
        return x

    def get(self, obj, name):
        v = obj['vals'][obj['names'].index(name)]
        return self.res(v) if isinstance(v, dict) else v

    def set(self, obj, name, value):
        obj['vals'][obj['names'].index(name)] = value

    def list(self, obj, name):
        lst = self.get(obj, name)
        items = self.get(lst, '_items')['items']
        return [self.res(v) for v in items[:self.get(lst, '_size')]]

    def next_id(self, value_type=False):
        """New object ID; value types (corners) use a negative sign."""
        self.last_id += 1
        return -self.last_id if value_type else self.last_id

    def check_ids(self):
        """Safety check: the game cannot load a level with a repeated ID."""
        seen = set()

        def walk(x):
            if not isinstance(x, dict):
                return
            if 'id' in x:
                if abs(x['id']) in seen:
                    raise ValueError('Duplicate object ID %d, the level was not saved.' % x['id'])
                seen.add(abs(x['id']))
            for v in x.get('vals', []) + x.get('items', []):
                walk(v)

        for record in self.records:
            walk(record)

    def append(self, list_name, template, **changes):
        """Copy an object, change its values and add it to a list."""
        new_id = self.next_id()
        meta = template['meta'] if template['t'] == 1 else template['id']
        obj = dict(template, t=1, id=new_id, meta=meta, vals=list(template['vals']))
        for key, value in changes.items():
            self.set(obj, key, value)
        self.ids[new_id] = obj
        self.records.insert(len(self.records) - 1, obj)  # before the end marker

        lst = self.get(self.root, list_name)
        arr = self.get(lst, '_items')
        size = self.get(lst, '_size')
        capacity = arr['lens'][0]
        while capacity < size + 1:
            capacity = max(4, capacity * 2)
        items = arr['items'][:size] + [{'t': 9, 'ref': new_id}]
        free = capacity - size - 1
        if free == 1:
            items.append({'t': 10})
        elif 1 < free < 256:
            items.append({'t': 13, 'n': free})
        elif free >= 256:
            items.append({'t': 14, 'n': free})
        arr['items'], arr['lens'] = items, [capacity]
        self.set(lst, '_size', size + 1)

    def new_object_id(self):
        """Props and weapons share IDs; used ones are stored in a bit mask."""
        mask = self.get(self.root, 'availablePropIDsBitmask')['items']
        for i in range(256, len(mask) * 8):
            if not mask[i // 8] >> (i % 8) & 1:
                mask[i // 8] |= 1 << (i % 8)
                return i
        raise ValueError('No free object IDs left. Use fewer weapons or props.')

    def to_bytes(self):
        name = W()
        name.string(self.name)
        body = W()
        for x in self.records:
            write(body, x)
        return self.version + bytes(name.b) + self.middle + bytes(body.b)

    def save(self, folder):
        self.check_ids()
        raw = self.to_bytes()
        data = lz4.block.compress(raw, mode='high_compression', store_size=False)
        data += struct.pack('<I', len(raw))
        folder.mkdir(parents=True, exist_ok=True)
        (folder / (folder.name + '.lev')).write_bytes(data)
        (folder / (folder.name + '.lev.lsb')).write_bytes(data)


def make_arena(level, enemies, weapons, seed):
    rng = random.Random(seed)
    room = level.list(level.root, 'roomStates')[0]
    corners = level.list(room, 'corners')
    xs = [level.get(c, 'x') for c in corners]
    zs = [level.get(c, 'y') for c in corners]   # floor plan y = in-game Z
    x0, x1, z0, z1 = min(xs), max(xs), min(zs), max(zs)
    grow = 10.0
    for c in corners:
        x, z = level.get(c, 'x'), level.get(c, 'y')
        level.set(c, 'x', x - grow if x == x0 else x + grow if x == x1 else x)
        level.set(c, 'y', z - grow if z == z0 else z + grow if z == z1 else z)
    # move zones together with the back wall
    for zone in level.list(level.root, 'zoneStates'):
        for c in level.list(zone, 'corners'):
            level.set(c, 'y', level.get(c, 'y') + grow)

    def spot():
        """Random spot in the newly added strips (left, right, back)."""
        side = rng.choice(['left', 'right', 'back'])
        if side == 'back':
            return rng.uniform(x0, x1), rng.uniform(z0 - grow + 2, z0 - 2)
        x = rng.uniform(x0 - grow + 2, x0 - 2) if side == 'left' else rng.uniform(x1 + 2, x1 + grow - 2)
        return x, rng.uniform(z0, z1 - 2)

    templates = level.list(level.root, 'characters')
    if enemies and not templates:
        raise ValueError('The base map needs at least one enemy.')
    next_id = max((level.get(c, 'id') for c in templates), default=-1) + 1
    for i in range(enemies):
        x, z = spot()
        level.append('characters', rng.choice(templates), id=next_id + i,
                     positionX=x, positionY=0.0, positionZ=z,
                     rotationY=rng.uniform(0, 360))

    templates = level.list(level.root, 'weapons')
    if weapons and not templates:
        raise ValueError('The base map needs at least one weapon.')
    for _ in range(weapons):
        x, z = spot()
        level.append('weapons', rng.choice(templates), id=level.new_object_id(),
                     positionX=x, positionY=0.8, positionZ=z)


# ---------- object copying and lists ----------
def add_top(level, obj):
    level.records.insert(len(level.records) - 1, obj)


def clone(level, obj):
    """Deep copy of an object (room, corner, wall...)."""
    new_id = level.next_id(obj['id'] < 0)
    new = dict(obj, id=new_id)
    if obj['t'] in (1, 4, 5):
        new.update(t=1, meta=obj['meta'] if obj['t'] == 1 else obj['id'])
    level.ids[new_id] = new

    def copy_value(v):
        if not isinstance(v, dict):
            return v
        if v['t'] == 9:
            target = level.res(v)
            if target['t'] == 6:
                return dict(v)
            c = clone(level, target)
            add_top(level, c)
            return {'t': 9, 'ref': c['id']}
        if v['t'] == 6:
            return {'t': 9, 'ref': v['id']}
        if 'id' in v:
            return clone(level, v)
        return dict(v)

    for key in ('vals', 'items'):
        if key in obj:
            new[key] = [copy_value(v) for v in obj[key]]
    return new


def new_copy(level, obj):
    c = clone(level, obj)
    add_top(level, c)
    return c


def set_list(level, owner, name, objects):
    """Set list contents and drop objects that are no longer used."""
    lst = level.get(owner, name)
    arr = level.get(lst, '_items')
    old = arr['items'][:level.get(lst, '_size')]
    inline = bool(old) and old[0]['t'] != 9   # e.g. corners are stored directly in the array
    if inline:
        used = {id(o) for o in objects}
        level.records = [r for r in level.records if id(r) not in used]
    else:
        keep = {o['id'] for o in objects}
        removed = {v['ref'] for v in old} - keep
        level.records = [r for r in level.records
                         if not (r['t'] == 1 and r.get('id') in removed)]
    capacity = max(4, arr['lens'][0])
    while capacity < len(objects):
        capacity *= 2
    items = list(objects) if inline else [{'t': 9, 'ref': o['id']} for o in objects]
    free = capacity - len(objects)
    if free == 1:
        items.append({'t': 10})
    elif 1 < free < 256:
        items.append({'t': 13, 'n': free})
    elif free >= 256:
        items.append({'t': 14, 'n': free})
    arr['items'], arr['lens'] = items, [capacity]
    level.set(lst, '_size', len(objects))


def resize(level, owner, name, count):
    """Return exactly `count` objects in the list (copying existing ones)."""
    objs = level.list(owner, name)
    if not objs:
        raise ValueError('The base map has nothing to copy in "%s".' % name)
    base = list(objs)
    while len(objs) < count:
        objs.append(new_copy(level, base[len(objs) % len(base)]))
    objs = objs[:count]
    set_list(level, owner, name, objs)
    return objs


def values(level, obj):
    return {n: level.get(obj, n) for n in obj['names']}


def apply(level, obj, **changes):
    for key, value in changes.items():
        level.set(obj, key, value)


# ---------- prison ----------
CELL_W, CELL_D, GAP, HALF = 8.0, 8.0, 1.0, 6.0   # cell size and half the corridor width
FIRST_Z = 5.0                                    # players spawn before this point
HEIGHT = 4.0


def rect(x0, x1, z0, z1):
    return [(x0, z0), (x1, z0), (x1, z1), (x0, z1)]


def plan_prison(cells, big=0):
    """Floor plan: corridor (room 0) with cells on both sides."""
    rows = [(FIRST_Z + i * (CELL_W + GAP), FIRST_Z + i * (CELL_W + GAP) + CELL_W)
            for i in range((cells + 1) // 2)]
    right = rows[:(cells + 1) // 2]
    left = rows[:cells // 2]
    common = rows[-1][1] + 1.0                   # start of the common area
    end = common + 4.0 * max(1, (big + 1) // 2) + 3.0

    corridor = [(-HALF, -6.0), (HALF, -6.0)]
    doors = []   # (corridor wall, cell number, cell wall)
    rooms = []
    for a, b in right:
        corridor.append((HALF, a))
        doors.append((len(corridor) - 1, len(rooms) + 1, 3))
        corridor.append((HALF, b))
        rooms.append(rect(HALF, HALF + CELL_D, a, b))
    corridor += [(HALF, end), (-HALF, end)]
    for a, b in reversed(left):
        corridor.append((-HALF, b))
        doors.append((len(corridor) - 1, len(rooms) + 1, 1))
        corridor.append((-HALF, a))
        rooms.append(rect(-HALF - CELL_D, -HALF, a, b))
    return [corridor] + rooms, doors, end, common


def set_wall_material(level, room, material):
    lst = level.get(room, 'wallMaterials')
    level.get(lst, '_items')['items'][0] = material
    level.set(lst, '_size', 1)


def build_rooms(level, polygons, doors, door, looks):
    existing = level.list(level.root, 'roomStates')
    template = existing[0]
    states = list(existing[:len(polygons)])
    while len(states) < len(polygons):
        states.append(new_copy(level, template))
    set_list(level, level.root, 'roomStates', states)

    walls_of = []
    for room_id, (state, polygon) in enumerate(zip(states, polygons)):
        level.set(state, 'roomID', room_id)
        look = looks[0] if room_id == 0 else looks[1]
        level.set(state, 'floorMaterial', look['floor'])
        level.set(state, 'ceilingMaterial', look['ceiling'])
        set_wall_material(level, state, look['wall'])
        apply(level, level.get(state, 'roomInfo'), wallHeight=HEIGHT, yPosition=0.0)
        corners = resize(level, state, 'corners', len(polygon))
        for corner, (x, z) in zip(corners, polygon):
            apply(level, corner, x=x, y=z)
        walls = resize(level, state, 'wallConnections', len(polygon))
        for wall in walls:
            apply(level, wall, otherRoomWallIndex=-1, otherRoomID=255,
                  doorType=0, doorProp=0)
        walls_of.append(walls)

    for corridor_wall, cell, cell_wall in doors:
        apply(level, walls_of[0][corridor_wall], otherRoomWallIndex=cell_wall,
              otherRoomID=cell, doorType=door['type'], doorProp=door['prop'])
        apply(level, walls_of[cell][cell_wall], otherRoomWallIndex=corridor_wall,
              otherRoomID=0, doorType=door['type'], doorProp=door['prop'])


ENVIRONMENT = ('ambientR', 'ambientG', 'ambientB', 'fogR', 'fogG', 'fogB',
               'colorGrading', 'sky')
CATEGORIES = ['Do not use', 'Cell: bed', 'Cell: toilet / sink',
              'Cell: table / bench', 'Corridor: large item', 'Bars (not used)']
UNUSED, BED, TOILET, TABLE, BIG, BARS = CATEGORIES
# names written by the earlier Czech version
OLD_NAMES = dict(zip(['Nepoužívat', 'Cela: postel', 'Cela: záchod/umyvadlo',
                      'Cela: stůl/lavice', 'Chodba: velká věc',
                      'Mříž (nepoužívat)'], CATEGORIES))

FROZEN = getattr(sys, 'frozen', False)     # True inside the .exe
APP_DIR = Path(sys.executable if FROZEN else __file__).resolve().parent
BUNDLE_DIR = Path(getattr(sys, '_MEIPASS', APP_DIR))
# The bundle is temporary, so the .exe saves the player's sorting in AppData.
USER_SETTINGS = (Path(os.environ.get('APPDATA', Path.home())) / 'PTTR Level Generator'
                 / 'predmety.json') if FROZEN else APP_DIR / 'predmety.json'


def default_file(name):
    """A file next to the program wins over the bundled one."""
    for folder in (APP_DIR, BUNDLE_DIR):
        if (folder / name).is_file():
            return str(folder / name)
    return ''


def default_output():
    profile = os.environ.get('USERPROFILE')
    if profile:
        game = Path(profile).joinpath('AppData', 'LocalLow', 'South East Games',
                                      'Paint The Town Red', 'CreatedLevels')
        if game.is_dir():
            return str(game)
    return str(APP_DIR)


def load_settings():
    path = USER_SETTINGS
    if not path.is_file():
        found = default_file('predmety.json')
        if not found:
            return {}
        path = Path(found)
    settings = json.loads(path.read_text(encoding='utf-8-sig'))
    for setup in settings.values():
        old = setup.get('category')
        setup['category'] = OLD_NAMES.get(old, old)
    return settings


def read_prison_sample(path):
    sample = Level(path)
    furniture = {}   # prop number -> sample values (mainly rotation)
    for p in sample.list(sample.root, 'props'):
        item = values(sample, p)
        furniture.setdefault(item['objectIndex'], item)
    door, looks = None, []
    for room in sample.list(sample.root, 'roomStates'):
        walls = sample.list(room, 'wallConnections')
        lst = sample.get(room, 'wallMaterials')
        looks.append({'floor': sample.get(room, 'floorMaterial'),
                      'ceiling': sample.get(room, 'ceilingMaterial'),
                      'wall': sample.get(lst, '_items')['items'][0]})
        for wall in walls:
            if sample.get(wall, 'doorType') and door is None:
                door = {'type': sample.get(wall, 'doorType'),
                        'prop': sample.get(wall, 'doorProp')}
    if not furniture or door is None:
        raise ValueError('The prison sample needs furniture and at least one door.')
    environment = {n: sample.get(sample.root, n) for n in ENVIRONMENT}
    # 1st sample room = corridor look, 2nd room = cell look
    return furniture, door, [looks[0], looks[-1]], environment


def turned(item, yaw):
    """Turn the sample rotation around the vertical Y axis only (degrees)."""
    s, c = math.sin(math.radians(yaw) / 2), math.cos(math.radians(yaw) / 2)
    x, y, z, w = (item['rotation' + a] for a in 'XYZW')
    return {'rotationX': c * x + s * z, 'rotationY': c * y + s * w,
            'rotationZ': c * z - s * x, 'rotationW': c * w - s * y}


def place(number, furniture, settings, x, z, normal):
    """One prop against a wall; normal = direction from wall into room."""
    setup = settings.get(str(number), {})
    gap = setup.get('gap', 1.0)
    yaw = math.degrees(math.atan2(*normal)) + setup.get('turn', 0)
    item = {k: v for k, v in furniture[number].items() if k != 'id'}
    item.update(turned(furniture[number], yaw))
    item.update(positionX=x + normal[0] * gap, positionY=0.0,
                positionZ=z + normal[1] * gap)
    return item


def put_props(level, items):
    if not items:
        raise ValueError('No prop has a category yet. '
                         'Click “Sort Props…” first.')
    for prop, item in zip(resize(level, level.root, 'props', len(items)), items):
        apply(level, prop, **item)


def read_characters(path):
    sample = Level(path)
    found = [values(sample, c) for c in sample.list(sample.root, 'characters')]
    if not found:
        raise ValueError('There are no characters in %s.' % Path(path).name)
    return found


def make_prison(level, prison_path, cells, per_cell, guards, weapons,
                seed, settings, prisoner_path='', guard_path=''):
    rng = random.Random(seed)
    furniture, door, looks, environment = read_prison_sample(prison_path)

    def group(category):
        return [n for n in sorted(furniture)
                if settings.get(str(n), {}).get('category') == category]

    big = group(BIG)
    polygons, doors, end, common = plan_prison(cells, len(big))
    build_rooms(level, polygons, doors, door, looks)
    apply(level, level.root, **environment)
    for zone in level.list(level.root, 'zoneStates'):
        for c, (x, z) in zip(level.list(zone, 'corners'),
                             rect(-2.0, 2.0, end - 2, end)):
            apply(level, c, x=x, y=z)

    def inside(room, margin):
        xs, zs = zip(*polygons[room])
        return (rng.uniform(min(xs) + margin, max(xs) - margin),
                rng.uniform(min(zs) + margin, max(zs) - margin))

    items = []
    beds, toilets, tables = group(BED), group(TOILET), group(TABLE)
    for cell in range(cells):
        xs, zs = zip(*polygons[cell + 1])
        side = 1 if max(xs) > 0 else -1          # right / left side of the corridor
        back = side * (HALF + CELL_D)            # back wall opposite the door
        low, high = min(zs), max(zs)
        if beds:     # side wall, at the back
            items.append(place(beds[cell % len(beds)], furniture, settings,
                               back - side * 2.5, low, (0, 1)))
        if toilets:  # back wall, corner opposite the bed
            items.append(place(toilets[cell % len(toilets)], furniture, settings,
                               back, high - 1.5, (-side, 0)))
        if tables:   # other side wall, closer to the door
            items.append(place(tables[cell % len(tables)], furniture, settings,
                               side * (HALF + 2.5), high, (0, -1)))
    for i, number in enumerate(big):             # common area at the end of the corridor
        side = 1 if i % 2 == 0 else -1
        items.append(place(number, furniture, settings, side * HALF,
                           common + 2.0 + (i // 2) * 4.0, (-side, 0)))
    put_props(level, items)

    # characters: prisoners in cells first, then guards in the corridor
    own = [values(level, c) for c in level.list(level.root, 'characters')]
    prisoner_types = read_characters(prisoner_path) if prisoner_path else own
    guard_types = read_characters(guard_path) if guard_path else own
    total = cells * per_cell + guards
    if total < 1:
        raise ValueError('The level needs at least one character.')
    people = resize(level, level.root, 'characters', total)
    for i, person in enumerate(people):
        if i < cells * per_cell:
            template = rng.choice(prisoner_types)
            x, z = inside(i // per_cell + 1, 2.0)
        else:
            template = rng.choice(guard_types)
            x, z = rng.uniform(-HALF + 1, HALF - 1), rng.uniform(FIRST_Z, end - 3)
        changes = {k: v for k, v in template.items() if k in person['names']}
        changes.update(id=i, positionX=x, positionY=0.0, positionZ=z,
                       rotationY=rng.uniform(0, 360))
        apply(level, person, **changes)

    # weapons on the corridor floor (keep at least one as a template)
    for weapon in resize(level, level.root, 'weapons', max(1, weapons)):
        apply(level, weapon, positionX=rng.uniform(-HALF + 1, HALF - 1),
              positionY=0.8, positionZ=rng.uniform(2.0, end - 3))

    renumber(level)


def renumber(level):
    """Give props and weapons new IDs and rebuild the bit mask."""
    mask = level.get(level.root, 'availablePropIDsBitmask')['items']
    mask[:] = [0] * len(mask)
    for name in ('props', 'weapons'):
        for obj in level.list(level.root, name):
            level.set(obj, 'id', level.new_object_id())


def make_catalog(level, prison_path):
    """All sample props in one line ahead of the player, ordered by number."""
    furniture, door, looks, environment = read_prison_sample(prison_path)
    numbers = sorted(furniture)
    end = 6.0 + 4.0 * len(numbers)
    build_rooms(level, [rect(-6.0, 6.0, -8.0, end)], [], door, looks)
    apply(level, level.root, **environment)
    for zone in level.list(level.root, 'zoneStates'):
        for c, (x, z) in zip(level.list(zone, 'corners'),
                             rect(3.0, 5.0, -7.0, -5.0)):
            apply(level, c, x=x, y=z)
    items = []
    for i, number in enumerate(numbers):
        item = {k: v for k, v in furniture[number].items() if k != 'id'}
        item.update(positionX=0.0, positionY=0.0, positionZ=6.0 + 4.0 * i)
        items.append(item)
    put_props(level, items)
    for name in ('characters', 'weapons'):   # one character and weapon at the back
        apply(level, resize(level, level.root, name, 1)[0],
              positionX=-4.0, positionZ=-7.0)
    renumber(level)


# ---------- window ----------
class App:
    FILES = [('base', 'Base map (required)'),
             ('prison', 'Prison sample'),
             ('prisoners', 'Prisoners-only map (optional)'),
             ('guards', 'Guards-only map (optional)')]
    NUMBERS = [('enemies', 'Arena: extra enemies', 12, 0, 80),
               ('cells', 'Prison: number of cells', 4, 2, 12),
               ('per_cell', 'Prisoners per cell', 1, 0, 4),
               ('guard_count', 'Guards in the corridor', 3, 0, 20),
               ('weapons', 'Weapons', 6, 1, 40),
               ('seed', 'Layout seed', 1, 0, 9999)]

    def __init__(self, root):
        root.title('Paint the Town Red – Level Generator')
        frame = ttk.Frame(root, padding=12)
        frame.grid()
        self.files, self.numbers = {}, {}
        self.out = tk.StringVar(value=default_output())
        self.kind = tk.StringVar(value='prison')
        row = 0
        for key, label in self.FILES + [('out', 'Save to folder')]:
            var = self.out if key == 'out' else tk.StringVar()
            if key in ('base', 'prison'):
                var.set(default_file('NewLevel490.lev' if key == 'base'
                                     else 'VezeniVzor.lev'))
            self.files[key] = var
            ttk.Label(frame, text=label).grid(row=row, column=0, sticky='w')
            ttk.Entry(frame, textvariable=var, width=45).grid(row=row, column=1, pady=2)
            ttk.Button(frame, text='Browse...',
                       command=lambda k=key: self.browse(k)).grid(row=row, column=2)
            row += 1
        ttk.Label(frame, text='Level type').grid(row=row, column=0, sticky='w', pady=8)
        kinds = ttk.Frame(frame)
        kinds.grid(row=row, column=1, sticky='w')
        ttk.Radiobutton(kinds, text='Arena', value='arena', variable=self.kind).pack(side='left')
        ttk.Radiobutton(kinds, text='Prison', value='prison', variable=self.kind).pack(side='left', padx=12)
        row += 1
        for key, label, default, low, high in self.NUMBERS:
            self.numbers[key] = (tk.StringVar(value=str(default)), low, high, label)
            ttk.Label(frame, text=label).grid(row=row, column=0, sticky='w')
            ttk.Spinbox(frame, from_=low, to=high, width=8,
                        textvariable=self.numbers[key][0]).grid(row=row, column=1, sticky='w', pady=1)
            row += 1
        buttons = ttk.Frame(frame)
        buttons.grid(row=row, column=0, columnspan=3, pady=8)
        for text, command in [('Prop Catalog', self.catalog),
                              ('Sort Props…', self.sort_window),
                              ('Generate Level', self.generate)]:
            ttk.Button(buttons, text=text, command=command).pack(side='left', padx=4)
        ttk.Button(buttons, text='Help', command=self.help).pack(side='left', padx=4)

    def help(self):
        messagebox.showinfo('Help', (
            'Quick start: choose Arena or Prison and click Generate Level. '
            'Then open the level in the in-game Level Editor.\n\n'
            'Generating again replaces the previous PTTR level of the same type.\n\n'
            'Prop Catalog: builds a level with every prop from the prison sample '
            'in one line, so you can identify them.\n'
            'Sort Props: choose where each prop goes, rotate it or move it '
            'away from the wall.\n\n'
            'Layout seed: change it to get a different random placement.'))

    def catalog(self):
        def job():
            level = Level(self.path('base'))
            level.name = 'PTTR Catalog'
            make_catalog(level, self.path('prison'))
            level.save(Path(self.out.get()) / 'PTTR_Catalog')
            return 'PTTR_Catalog'
        self.run(job)

    def sort_window(self):
        try:
            furniture = read_prison_sample(self.path('prison'))[0]
            settings = load_settings()
        except Exception as error:
            messagebox.showerror('Something went wrong', str(error))
            return
        window = tk.Toplevel()
        window.title('Sort Props')
        heads = ['Catalog position', 'Prop ID', 'Category', 'Rotate °', 'Wall distance']
        for column, text in enumerate(heads):
            ttk.Label(window, text=text).grid(row=0, column=column, padx=6)
        rows = {}
        for i, number in enumerate(sorted(furniture), start=1):
            old = settings.get(str(number), {})
            category = tk.StringVar(value=old.get('category', UNUSED))
            turn = tk.StringVar(value=str(old.get('turn', 0)))
            gap = tk.StringVar(value=str(old.get('gap', 1.0)))
            ttk.Label(window, text=str(i)).grid(row=i, column=0)
            ttk.Label(window, text=str(number)).grid(row=i, column=1)
            ttk.Combobox(window, textvariable=category, values=CATEGORIES,
                         state='readonly', width=24).grid(row=i, column=2)
            ttk.Combobox(window, textvariable=turn, values=['0', '90', '180', '270'],
                         state='readonly', width=5).grid(row=i, column=3)
            ttk.Entry(window, textvariable=gap, width=6).grid(row=i, column=4)
            rows[str(number)] = (category, turn, gap)

        def save():
            try:
                for number, (category, turn, gap) in rows.items():
                    settings[number] = {'category': category.get(), 'turn': int(turn.get()),
                                        'gap': float(gap.get().replace(',', '.'))}
                USER_SETTINGS.parent.mkdir(parents=True, exist_ok=True)
                USER_SETTINGS.write_text(json.dumps(settings, indent=1), encoding='utf-8')
            except (ValueError, OSError) as error:
                messagebox.showerror('Could not save', str(error))
                return
            window.destroy()

        ttk.Button(window, text='Save', command=save).grid(
            row=len(rows) + 1, column=0, columnspan=5, pady=8)

    def browse(self, key):
        path = filedialog.askdirectory() if key == 'out' else filedialog.askopenfilename(
            filetypes=[('Level files', '*.lev *.txt *.lsb'), ('All files', '*.*')])
        if path:
            self.files[key].set(path)

    def path(self, key, required=True):
        value = self.files[key].get().strip()
        if required and not value:
            raise ValueError('Select a file: ' + dict(self.FILES)[key])
        return value

    def number(self, key):
        var, low, high, label = self.numbers[key]
        try:
            value = int(var.get())
        except ValueError:
            raise ValueError(label + ': enter a whole number.')
        if not low <= value <= high:
            raise ValueError('%s: allowed range is %d to %d.' % (label, low, high))
        return value

    def prison(self, name):
        level = Level(self.path('base'))
        level.name = name.replace('_', ' ')
        make_prison(level, self.path('prison'), self.number('cells'),
                    self.number('per_cell'), self.number('guard_count'),
                    self.number('weapons'), self.number('seed'), load_settings(),
                    self.path('prisoners', False), self.path('guards', False))
        level.save(Path(self.out.get()) / name)

    def generate(self):
        def job():
            if self.kind.get() == 'prison':
                self.prison('PTTR_Prison')
                return 'PTTR_Prison'
            level = Level(self.path('base'))
            level.name = 'PTTR Arena'
            make_arena(level, self.number('enemies'), self.number('weapons'),
                       self.number('seed'))
            level.save(Path(self.out.get()) / 'PTTR_Arena')
            return 'PTTR_Arena'
        self.run(job)

    def run(self, job):
        try:
            made = job()
        except Exception as error:
            messagebox.showerror('Something went wrong', str(error))
        else:
            messagebox.showinfo('Done', 'Level created: ' + made + '\nFolder: ' + self.out.get())


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == '__main__':
    main()
