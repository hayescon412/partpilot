# PartPilot core - spec -> engineering checks -> parametric Fusion model
# Family 1: tube_mount_plate (U-bolt saddle plate for mounting things to round tube)
# Units in specs are inches. Fusion internal units are cm.

import math
IN = 2.54


def up8(x):
    return math.ceil(x * 8 - 1e-9) / 8.0

# Standard U-bolt rod sizes by tube OD (common catalog pairings, inches)
UBOLT_ROD = [(1.0, 0.25), (1.66, 0.3125), (2.375, 0.375), (3.5, 0.5), (6.625, 0.625)]
CLEAR = {0.25: 0.281, 0.3125: 0.344, 0.375: 0.406, 0.5: 0.531, 0.625: 0.656}
TAP = {'#10-24': 0.1495, '1/4-20': 0.201, '5/16-18': 0.257, '3/8-16': 0.3125}
NOMINAL = {'#10-24': 0.19, '1/4-20': 0.25, '5/16-18': 0.3125, '3/8-16': 0.375}

DEFAULTS = dict(family='tube_mount_plate', material='6061-T6 aluminum',
                tube_od=2.0, plate_t=0.25, plate_l=None, plate_w=None, corner_r=0.25,
                ubolt_rod=None, mount_thread='1/4-20', mount_count=2, mount_spacing=None,
                edge_break=0.02)


def complete(spec):
    """Fill in defaults and derived sizes. Returns a new dict."""
    s = dict(DEFAULTS)
    s.update({k: v for k, v in spec.items() if v is not None})
    od = s['tube_od']
    if not s['ubolt_rod']:
        s['ubolt_rod'] = next((r for lim, r in UBOLT_ROD if od <= lim), 0.75)
    s['ubolt_hole'] = CLEAR.get(s['ubolt_rod'], round(s['ubolt_rod'] + 0.031, 3))
    s['ubolt_spacing'] = round(od + s['ubolt_rod'], 4)             # U-bolt leg centers
    s['mount_tap_drill'] = TAP[s['mount_thread']]
    mnom = NOMINAL[s['mount_thread']]
    edge_u = 1.5 * s['ubolt_hole']
    if not s['plate_w']:
        s['plate_w'] = up8(s['ubolt_spacing'] + 2 * max(edge_u, s['ubolt_hole'] / 2 + 0.375))
    if not s['mount_spacing']:
        s['mount_spacing'] = up8(max(2 * (s['ubolt_hole'] / 2 + mnom / 2 + 0.75), 3.0))
    if not s['plate_l']:
        s['plate_l'] = up8(s['mount_spacing'] + 2 * max(2 * mnom, 0.5))
    return s


def check(s):
    """Engineering checks. Returns (errors, warnings) as lists of strings."""
    err, warn = [], []
    L, W, T = s['plate_l'], s['plate_w'], s['plate_t']
    mnom = NOMINAL[s['mount_thread']]
    # hole edge distance: rule of thumb >= 1.5 x hole diameter, center to edge
    uy = s['ubolt_spacing'] / 2
    if W / 2 - uy < 1.5 * s['ubolt_hole'] - 1e-9:
        err.append('U-bolt holes too close to the plate edge: widen the plate to at least %.3f in.'
                   % (s['ubolt_spacing'] + 2 * 1.5 * s['ubolt_hole']))
    mx = s['mount_spacing'] / 2
    if L / 2 - mx < 1.5 * mnom:
        err.append('Mount holes too close to the plate end: lengthen the plate to at least %.3f in.'
                   % (s['mount_spacing'] + 3 * mnom))
    # mount holes must not land on the U-bolt holes
    if mx < s['ubolt_hole'] / 2 + mnom / 2 + 0.25:
        err.append('Mount holes overlap the U-bolt holes: increase mount spacing.')
    # thread engagement in the plate
    threads = T * {'#10-24': 24, '1/4-20': 20, '5/16-18': 18, '3/8-16': 16}[s['mount_thread']]
    if threads < 5:
        warn.append('Only %.1f threads of engagement in %.3f in plate. Use a thicker plate or nuts.' % (threads, T))
    elif T < 1.5 * mnom:
        warn.append('%.1f threads engaged in aluminum: fine for a light guard. For real loads, '
                    'use 1.5x diameter engagement (%.3f in) or a helicoil.' % (threads, 1.5 * mnom))
    if s['corner_r'] * 2 > min(L, W):
        err.append('Corner radius too large for the plate.')
    if T < 0.125:
        err.append('Plate thinner than 1/8 in: too flimsy to clamp with a U-bolt.')
    warn.append('Tapped mount holes go through the plate: screws must not stick out past the '
                'back face or they hit the tube (max screw length = guard thickness + %.3f in).' % T)
    return err, warn


def summary(s):
    return ('Tube mount plate %.3f x %.3f x %.3f in, %s\n'
            'For %.3f in OD tube, %.3f in U-bolt (holes %.3f in at %.4f in centers)\n'
            '%d x %s tapped mount holes at %.3f in centers'
            % (s['plate_l'], s['plate_w'], s['plate_t'], s['material'], s['tube_od'],
               s['ubolt_rod'], s['ubolt_hole'], s['ubolt_spacing'], s['mount_count'],
               s['mount_thread'], s['mount_spacing']))


def build(design, s, app):
    """Build the part as real, editable Fusion features driven by user parameters."""
    import adsk.core, adsk.fusion
    P = adsk.core.Point3D.create
    S = adsk.core.ValueInput.createByString
    up = design.userParameters

    def param(name, val, unit='in', note=''):
        expr = '%g %s' % (val, unit) if unit else '%g' % val
        p = up.itemByName(name)
        if p:
            p.expression = expr
        else:
            up.add(name, S(expr), unit, note)

    param('pp_plate_l', s['plate_l'], note='Plate length')
    param('pp_plate_w', s['plate_w'], note='Plate width')
    param('pp_plate_t', s['plate_t'], note='Plate thickness')
    param('pp_corner_r', s['corner_r'], note='Corner radius')
    param('pp_tube_od', s['tube_od'], note='Tube OD')
    param('pp_ubolt_rod', s['ubolt_rod'], note='U-bolt rod diameter')
    p = up.itemByName('pp_ubolt_spacing')
    if p:
        p.expression = 'pp_tube_od + pp_ubolt_rod'
    else:
        up.add('pp_ubolt_spacing', S('pp_tube_od + pp_ubolt_rod'), 'in', 'U-bolt leg centers (tube OD + rod)')
    param('pp_ubolt_hole', s['ubolt_hole'], note='U-bolt clearance hole')
    param('pp_mount_spacing', s['mount_spacing'], note='Mount hole centers')
    param('pp_tap_drill', s['mount_tap_drill'], note='Tap drill for ' + s['mount_thread'])

    root = design.rootComponent
    try:
        occ = root.occurrences.addNewComponent(adsk.core.Matrix3D.create())
        comp = occ.component
        comp.name = 'Tube Mount Plate'
    except RuntimeError:
        comp = root  # Part Design documents allow only one component (and its name is the document's)

    # 1. Plate outline, centered on the origin, driven by parameters
    sk = comp.sketches.add(comp.xYConstructionPlane)
    sk.name = 'Plate outline'
    lines = sk.sketchCurves.sketchLines.addCenterPointRectangle(
        P(0, 0, 0), P(s['plate_l'] / 2 * IN, s['plate_w'] / 2 * IN, 0))
    dims = sk.sketchDimensions
    H = adsk.fusion.DimensionOrientations.HorizontalDimensionOrientation
    Vt = adsk.fusion.DimensionOrientations.VerticalDimensionOrientation
    for i in range(lines.count):
        ln = lines.item(i)
        a, b = ln.startSketchPoint.geometry, ln.endSketchPoint.geometry
        mid = P((a.x + b.x) / 2 * 1.15, (a.y + b.y) / 2 * 1.15, 0)
        if abs(a.y - b.y) < 1e-6 and a.y > 0:      # top edge: length, and centered on the origin
            dims.addDistanceDimension(ln.startSketchPoint, ln.endSketchPoint, H, mid).parameter.expression = 'pp_plate_l'
            dims.addDistanceDimension(sk.originPoint, ln.startSketchPoint, Vt,
                                      P(a.x * 0.3, a.y * 0.5, 0)).parameter.expression = 'pp_plate_w / 2'
        if abs(a.x - b.x) < 1e-6 and a.x > 0:      # right edge: width, and centered on the origin
            dims.addDistanceDimension(ln.startSketchPoint, ln.endSketchPoint, Vt, mid).parameter.expression = 'pp_plate_w'
            dims.addDistanceDimension(sk.originPoint, ln.startSketchPoint, H,
                                      P(a.x * 0.5, a.y * 0.3, 0)).parameter.expression = 'pp_plate_l / 2'
    ext_in = comp.features.extrudeFeatures.createInput(sk.profiles.item(0),
                                                       adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
    ext_in.setDistanceExtent(False, S('pp_plate_t'))
    ext = comp.features.extrudeFeatures.add(ext_in)
    ext.name = 'Plate'
    body = ext.bodies.item(0)
    body.name = 'Tube Mount Plate'

    # 2. Corner radii on the four vertical edges
    edges = adsk.core.ObjectCollection.create()
    for e in body.edges:
        a, b = e.startVertex.geometry, e.endVertex.geometry
        if abs(a.x - b.x) < 1e-6 and abs(a.y - b.y) < 1e-6:
            edges.add(e)
    fil = comp.features.filletFeatures
    f_in = fil.createInput()
    try:
        f_in.edgeSetInputs.addConstantRadiusEdgeSet(edges, S('pp_corner_r'), False)
    except AttributeError:
        f_in.addConstantRadiusEdgeSet(edges, S('pp_corner_r'), False)
    fil.add(f_in).name = 'Corner radii'

    # 3. Hole points on the top face, dimensioned from the origin with parameters
    top = max((f for f in body.faces if f.geometry.surfaceType == adsk.core.SurfaceTypes.PlaneSurfaceType),
              key=lambda f: f.pointOnFace.z)
    hs = comp.sketches.add(top)
    hs.name = 'Hole locations'
    org = hs.project(comp.originConstructionPoint).item(0)
    T = s['plate_t'] * IN

    def pts(coords, xexpr, yexpr):
        col = adsk.core.ObjectCollection.create()
        for x, y in coords:
            sp = hs.sketchPoints.add(hs.modelToSketchSpace(P(x * IN, y * IN, T)))
            if xexpr:
                hs.sketchDimensions.addDistanceDimension(org, sp,
                    adsk.fusion.DimensionOrientations.HorizontalDimensionOrientation,
                    hs.modelToSketchSpace(P(x * IN / 2, (y + 0.4) * IN, T))).parameter.expression = xexpr
            else:
                ln = hs.sketchCurves.sketchLines.addByTwoPoints(org, sp)
                ln.isConstruction = True
                hs.geometricConstraints.addVertical(ln)
            if yexpr:
                hs.sketchDimensions.addDistanceDimension(org, sp,
                    adsk.fusion.DimensionOrientations.VerticalDimensionOrientation,
                    hs.modelToSketchSpace(P((x + 0.4) * IN, y * IN / 2, T))).parameter.expression = yexpr
            else:
                ln = hs.sketchCurves.sketchLines.addByTwoPoints(org, sp)
                ln.isConstruction = True
                hs.geometricConstraints.addHorizontal(ln)
            col.add(sp)
        return col

    uy = s['ubolt_spacing'] / 2
    ub = pts([(0, uy), (0, -uy)], None, 'pp_ubolt_spacing / 2')
    mx = s['mount_spacing'] / 2
    mp = pts([(mx, 0), (-mx, 0)], 'pp_mount_spacing / 2', None)

    # Holes: sketch circles on the hole points, then cut through all
    def circles(col, dia_expr, dia):
        for k in range(col.count):
            sp = col.item(k)
            c = hs.sketchCurves.sketchCircles.addByCenterRadius(sp, dia / 2 * IN)
            g = sp.geometry
            hs.sketchDimensions.addDiameterDimension(
                c, adsk.core.Point3D.create(g.x + dia * IN, g.y + dia * IN, 0)).parameter.expression = dia_expr

    def cut(dia, name):
        target = math.pi * (dia / 2 * IN) ** 2
        profs = adsk.core.ObjectCollection.create()
        for k in range(hs.profiles.count):
            pr = hs.profiles.item(k)
            if abs(pr.areaProperties().area - target) < target * 0.02:
                profs.add(pr)
        c_in = comp.features.extrudeFeatures.createInput(profs, adsk.fusion.FeatureOperations.CutFeatureOperation)
        c_in.setOneSideExtent(adsk.fusion.ThroughAllExtentDefinition.create(),
                              adsk.fusion.ExtentDirections.NegativeExtentDirection)
        c_in.participantBodies = [body]
        f = comp.features.extrudeFeatures.add(c_in)
        f.name = name
        return f

    circles(ub, 'pp_ubolt_hole', s['ubolt_hole'])
    circles(mp, 'pp_tap_drill', s['mount_tap_drill'])
    hu = cut(s['ubolt_hole'], 'U-bolt holes')
    hm = cut(s['mount_tap_drill'], 'Mount holes (tap drill)')

    # 4. Cosmetic threads on the mount holes
    thread_note = ''
    try:
        tf = comp.features.threadFeatures
        faces = adsk.core.ObjectCollection.create()
        for f in hm.sideFaces:
            if f.geometry.surfaceType == adsk.core.SurfaceTypes.CylinderSurfaceType:
                faces.add(f)
        q = tf.threadDataQuery
        ttype = 'ANSI Unified Screw Threads'
        desig = s['mount_thread'] if s['mount_thread'].startswith('#') else s['mount_thread'] + ' UNC'
        info = tf.createThreadInfo(True, ttype, desig, '2B')
        t_in = tf.createInput(faces, info)
        t_in.isFullLength = True
        t_in.isModeled = False
        tf.add(t_in).name = s['mount_thread'] + ' threads'
    except Exception as ex:
        thread_note = 'threads skipped: %s' % ex

    # 5. Material
    try:
        for li in range(app.materialLibraries.count):
            lib = app.materialLibraries.item(li)
            if 'Material' not in lib.name:
                continue
            m = lib.materials.itemByName('Aluminum 6061')
            if m:
                body.material = m
                break
    except Exception:
        pass
    return comp, body, thread_note
