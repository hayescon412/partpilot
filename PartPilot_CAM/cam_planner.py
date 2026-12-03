# PartPilot CAM planner (cam_planner.py) - pure Python, no Fusion imports, so it can be tested anywhere.
# Turns "which machine, which material, which holes" into a tool list, feeds and speeds,
# and an operation plan. PartPilot_CAM.py applies the plan inside Fusion.
import math

# ----------------------------------------------------------------------------- machines
# "Universal": each machine is just a speed limit plus the words to find its post.
MACHINES = {
    'haas':       dict(name='Haas VF-4', max_rpm=8100, post=[['haas', 'next generation'], ['haas']],
                       first_program=1001, rigid_tap=True),
    'fanuc':      dict(name='Generic Fanuc mill', max_rpm=10000, post=[['fanuc']],
                       first_program=1001, rigid_tap=True),
    'heidenhain': dict(name='Heidenhain TNC mill', max_rpm=12000, post=[['heidenhain']],
                       first_program=1001, rigid_tap=True),
    'grbl':       dict(name='Hobby router (Grbl)', max_rpm=24000, post=[['grbl']],
                       first_program=1, rigid_tap=False),
}

# ----------------------------------------------------------------------------- materials
# SFM by tool family, chip load per tooth for a 1/4" end mill, drill feed per rev as a
# fraction of diameter. Conservative starting values for a rigid VMC with flood coolant.
MATERIALS = {
    '6061':  dict(name='Aluminum 6061', spot=400, drill=250, tap=50, mill=800,
                  ipt_quarter=0.0020, ipr_per_d=0.020, stepdown_d=0.5),
    'steel': dict(name='Mild steel (1018)', spot=150, drill=80, tap=20, mill=350,
                  ipt_quarter=0.0012, ipr_per_d=0.015, stepdown_d=0.25),
}

THREAD_PITCH = {'#10-24': 1 / 24, '1/4-20': 1 / 20, '5/16-18': 1 / 18, '3/8-16': 1 / 16}
TAP_DRILL_NAME = {0.1495: '#25', 0.201: '#7', 0.257: 'F', 0.3125: '5/16'}
THREAD_MAJOR = {'#10-24': 0.190, '1/4-20': 0.250, '5/16-18': 0.3125, '3/8-16': 0.375}


def pick_material(material_name):
    n = (material_name or '').lower()
    if 'steel' in n or 'iron' in n:
        return 'steel'
    return '6061'


def rpm(sfm, dia, max_rpm):
    return int(min(sfm * 3.82 / dia, max_rpm) // 10 * 10)


def plan(machine_key, material_key, thread, tap_drill, ubolt_hole, plate_t):
    """Everything the Fusion side needs, in inches and rpm. Returns (tools, ops, notes)."""
    m = MACHINES[machine_key]
    mat = MATERIALS[material_key]
    notes = []
    max_rpm = m['max_rpm']
    pitch = THREAD_PITCH[thread]
    major = THREAD_MAJOR[thread]

    endmill_d = 0.25 if ubolt_hole >= 0.33 else 0.125
    spot_d = 0.5

    tools = [
        dict(key='spot', number=1, type='spot drill', d=spot_d, angle=90, flutes=2,
             flute_len=0.5, oal=2.5, shank=spot_d, desc='1/2" 90 deg spot drill',
             rpm=rpm(mat['spot'], spot_d, max_rpm)),
        dict(key='drill', number=2, type='drill', d=tap_drill, angle=118, flutes=2,
             flute_len=max(1.5, plate_t + 0.5), oal=3.5, shank=tap_drill,
             desc='%s (%.4f) drill' % (TAP_DRILL_NAME.get(tap_drill, ''), tap_drill),
             rpm=rpm(mat['drill'], tap_drill, max_rpm)),
        dict(key='tap', number=3, type='tap right hand', d=major, pitch=pitch, flutes=3,
             flute_len=0.75, oal=2.5, shank=major, desc='%s tap' % thread,
             rpm=min(rpm(mat['tap'], major, max_rpm), 1000)),
        dict(key='endmill', number=4, type='flat end mill', d=endmill_d, flutes=3,
             flute_len=max(0.75, plate_t + 0.25), oal=2.5, shank=endmill_d,
             desc='%s" 3FL carbide end mill' % ('1/4' if endmill_d == 0.25 else '1/8'),
             rpm=rpm(mat['mill'], endmill_d, max_rpm)),
    ]
    T = {t['key']: t for t in tools}

    T['spot']['feed'] = round(T['spot']['rpm'] * 0.002, 1)
    T['drill']['feed'] = round(T['drill']['rpm'] * mat['ipr_per_d'] * tap_drill, 1)
    T['tap']['feed'] = round(T['tap']['rpm'] * pitch, 2)          # rigid tap: feed = rpm x pitch
    ipt = mat['ipt_quarter'] * endmill_d / 0.25
    T['endmill']['feed'] = round(T['endmill']['rpm'] * T['endmill']['flutes'] * ipt, 1)
    T['endmill']['plunge'] = round(T['endmill']['feed'] / 3, 1)

    # Spot just past the drill diameter so the drill starts true and the hole gets a small chamfer
    spot_depth = round((tap_drill + 0.02) / 2 / math.tan(math.radians(45)), 3)
    stepdown = round(min(mat['stepdown_d'] * endmill_d, plate_t), 4)
    ops = [
        dict(key='spot', strategy='drill', tool='spot', name='Spot drill tapped holes',
             cycle='drilling', depth_from_top=spot_depth, holes='tap'),
        dict(key='drill', strategy='drill', tool='drill', name='Drill tapped holes',
             cycle='chip-breaking', peck=round(min(2 * tap_drill, 0.1), 3), through=0.04, holes='tap'),
        dict(key='tap', strategy='drill', tool='tap', name='Tap %s' % thread,
             cycle='tapping', through=0.20, holes='tap'),   # plug tap: ~3 threads of lead past the bottom
        dict(key='bore', strategy='bore', tool='endmill', name='Helical bore U-bolt holes',
             pitch=round(endmill_d * 0.15, 3), through=0.03, holes='ubolt'),
        dict(key='profile', strategy='contour2d', tool='endmill', name='Profile with tabs',
             stepdown=stepdown, through=0.02, tab_w=0.25, tab_h=0.04, tab_spacing=2.0),
    ]
    if not m['rigid_tap']:
        notes.append('%s has no rigid tapping - tap by hand or swap the tap op for thread milling.' % m['name'])
    if T['endmill']['rpm'] >= max_rpm:
        notes.append('End mill is capped at the %d rpm spindle limit; feed is scaled to match.' % max_rpm)
    return tools, ops, notes


def summary(machine_key, material_key, tools, ops):
    m = MACHINES[machine_key]
    lines = ['%s  |  %s' % (m['name'], MATERIALS[material_key]['name']), '']
    for t in tools:
        lines.append('T%d  %-28s %5d rpm  %6.1f ipm' % (t['number'], t['desc'], t['rpm'], t['feed']))
    lines.append('')
    for i, o in enumerate(ops, 1):
        lines.append('%d. %s' % (i, o['name']))
    return '\n'.join(lines)


if __name__ == '__main__':
    tools, ops, notes = plan('haas', '6061', '1/4-20', 0.201, 0.406, 0.25)
    print(summary('haas', '6061', tools, ops))
    print(notes)
