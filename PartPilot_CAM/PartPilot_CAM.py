# PartPilot CAM - turns a PartPilot tube mount plate into a machining setup,
# toolpaths and G-code: spot, drill, rigid tap, helical bore, profile with tabs.
# One NC program per tool (works with Fusion Personal Use).
# Run from Shift+S > Scripts with the plate design open.
import adsk.core, adsk.fusion, adsk.cam, traceback, os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import importlib, cam_planner as planner
importlib.reload(planner)

TITLE = 'PartPilot CAM'
IN = 2.54


def setp(params, name, expr, notes, label=None):
    """Set one CAM parameter by expression; log a plain-English note if it fails."""
    try:
        params.itemByName(name).expression = expr
        return True
    except:
        if notes is not None:
            notes.append('Could not set %s (%s) - check it by hand.' % (label or name, expr))
        return False


def user_param(design, name):
    p = design.userParameters.itemByName(name)
    return p


def find_plate(design):
    for comp in [design.rootComponent] + [o.component for o in design.rootComponent.allOccurrences]:
        for b in comp.bRepBodies:
            if b.isSolid:
                return b
    return None


def hole_faces(body, dia_in):
    r = dia_in * IN / 2
    out = []
    for f in body.faces:
        g = f.geometry
        if isinstance(g, adsk.core.Cylinder) and abs(g.radius - r) < 0.002:
            out.append(f)
    return out


def bottom_face(body):
    best = None
    for f in body.faces:
        g = f.geometry
        if isinstance(g, adsk.core.Plane):
            ok, n = f.evaluator.getNormalAtPoint(f.pointOnFace)
            if ok and n.z < -0.99:
                if best is None or f.area > best.area:
                    best = f
    return best


def make_tool(t, notes):
    geo = dict(DC=t['d'], LCF=t['flute_len'], OAL=t['oal'], SFDM=t['shank'], NOF=t['flutes'],
               LB=t['flute_len'] + 0.25)
    if 'angle' in t:
        geo['SIG'] = t['angle']
    if 'pitch' in t:
        geo['TP'] = t['pitch']
    data = {'type': t['type'], 'unit': 'inches', 'BMC': 'carbide' if t['key'] != 'drill' else 'hss',
            'description': t['desc'], 'geometry': geo,
            'post-process': {'number': t['number'], 'length-offset': t['number'], 'diameter-offset': t['number']}}
    tool = None
    try:
        tool = adsk.cam.Tool.createFromJson(json.dumps(data))
    except:
        tool = None
    if tool is None:
        tool = library_tool(t['type'])
    if tool is None:
        raise Exception('Could not create the %s tool.' % t['desc'])
    p = tool.parameters
    setp(p, 'tool_unit', "'inches'", None)
    setp(p, 'tool_number', str(t['number']), notes, 'T%d number' % t['number'])
    setp(p, 'tool_diameter', '%.4f in' % t['d'], notes, 'T%d diameter' % t['number'])
    setp(p, 'tool_fluteLength', '%.3f in' % t['flute_len'], None)
    setp(p, 'tool_overallLength', '%.3f in' % t['oal'], None)
    setp(p, 'tool_shaftDiameter', '%.4f in' % t['shank'], None)
    setp(p, 'tool_numberOfFlutes', str(t['flutes']), None)
    setp(p, 'tool_description', "'%s'" % t['desc'].replace("'", ''), None)
    if 'angle' in t:
        setp(p, 'tool_tipAngle', '%d deg' % t['angle'], None)
    if 'pitch' in t:
        setp(p, 'tool_threadPitch', '%.4f in' % t['pitch'], notes, 'tap pitch')
    return tool


def library_tool(tool_type):
    libs = adsk.cam.CAMManager.get().libraryManager.toolLibraries

    def urls(folder):
        out = [u.toString() for u in libs.childAssetURLs(folder)]
        for sub in libs.childFolderURLs(folder):
            out += urls(sub)
        return out
    try:
        all_urls = urls(libs.urlByLocation(adsk.cam.LibraryLocations.Fusion360LibraryLocation))
        all_urls.sort(key=lambda u: 0 if 'Inch' in u else 1)
        for u in all_urls:
            lib = libs.toolLibraryAtURL(adsk.core.URL.create(u))
            q = lib.createQuery()
            q.criteria.add('tool_type', adsk.core.ValueInput.createByString(tool_type))
            res = q.execute()
            if len(res):
                return res[0].tool
    except:
        pass
    return None


def find_post(keyword_sets, notes):
    lib = adsk.cam.CAMManager.get().libraryManager.postLibrary
    q = lib.createQuery(adsk.cam.LibraryLocations.Fusion360LibraryLocation)
    q.capability = adsk.cam.PostCapabilities.Milling
    cfgs = list(q.execute())
    for words in keyword_sets:
        for cfg in cfgs:
            text = (cfg.description + ' ' + getattr(cfg, 'vendor', '')).lower()
            if all(w in text for w in words):
                url = lib.importPostConfiguration(cfg, adsk.core.URL.create('user://'),
                                                  'PartPilot_%s.cps' % '_'.join(words[0].split()))
                return lib.postConfigurationAtURL(url), cfg.description
    notes.append('No post matching %s in the Fusion library - post by hand.' % keyword_sets[0])
    return None, ''


def ask_machine(ui):
    keys = list(planner.MACHINES)
    text, cancelled = ui.inputBox('Machine? (%s)' % ' / '.join(keys), TITLE, 'haas')
    if cancelled:
        return None
    text = text.strip().lower()
    for k in keys:
        if k in text or text in k:
            return k
    return 'haas'


def run(context):
    ui = None
    done, notes = [], []
    try:
        app = adsk.core.Application.get()
        ui = app.userInterface
        doc = app.activeDocument
        design = adsk.fusion.Design.cast(doc.products.itemByProductType('DesignProductType'))
        if not design or not user_param(design, 'pp_tap_drill'):
            ui.messageBox('Open a design built by PartPilot first (it needs the pp_ parameters).', TITLE)
            return

        # ---- read the part
        tap_p = user_param(design, 'pp_tap_drill')
        tap_drill = round(tap_p.value / IN, 4)
        ubolt_hole = round(user_param(design, 'pp_ubolt_hole').value / IN, 4)
        plate_t = round(user_param(design, 'pp_plate_t').value / IN, 4)
        thread = next((th for th in planner.THREAD_PITCH if th in (tap_p.comment or '')), None)
        if thread is None:
            thread = next((th for th, d in (('#10-24', 0.1495), ('1/4-20', 0.201), ('5/16-18', 0.257),
                                             ('3/8-16', 0.3125)) if abs(d - tap_drill) < 0.002), '1/4-20')
        body = find_plate(design)
        if body is None:
            ui.messageBox('No solid body found.', TITLE)
            return
        material = planner.pick_material(body.material.name if body.material else '')

        machine = ask_machine(ui)
        if machine is None:
            return
        tools, ops, plan_notes = planner.plan(machine, material, thread, tap_drill, ubolt_hole, plate_t)
        notes += plan_notes
        msg = planner.summary(machine, material, tools, ops)
        if ui.messageBox('PartPilot CAM plan:\n\n' + msg + '\n\nBuild the setup, toolpaths and G-code?',
                         TITLE, adsk.core.MessageBoxButtonTypes.YesNoButtonType) != adsk.core.DialogResults.DialogYes:
            return

        tap_faces = hole_faces(body, tap_drill)
        ubolt_faces = hole_faces(body, ubolt_hole)
        bot = bottom_face(body)

        # ---- manufacture workspace + setup
        ui.workspaces.itemById('CAMEnvironment').activate()
        cam = adsk.cam.CAM.cast(doc.products.itemByProductType('CAMProductType'))
        s_in = cam.setups.createInput(adsk.cam.OperationTypes.MillingOperation)
        s_in.models = [body]
        setup = cam.setups.add(s_in)
        setup.name = 'PartPilot - %s' % planner.MACHINES[machine]['name']
        setup.stockMode = adsk.cam.SetupStockModes.RelativeBoxStock
        sp = setup.parameters
        setp(sp, 'job_stockOffsetMode', "'simple'", notes, 'stock offset mode')
        setp(sp, 'job_stockOffsetSides', '0.25 in', notes, 'stock side offset')
        setp(sp, 'job_stockOffsetTop', '0 in', notes, 'stock top offset')
        ok = setp(sp, 'wcs_origin_mode', "'stockPoint'", None)
        ok = setp(sp, 'wcs_origin_boxPoint', "'top center'", None) and ok
        if not ok:
            try:
                sp.itemByName('wcs_origin_boxPoint').value.value = 'top center'
            except:
                notes.append('Set the WCS to top center of the stock by hand (Setup > Setup tab).')
        done.append('Setup: %s stock +0.25" sides, WCS top center' % planner.MATERIALS[material]['name'])

        # ---- tools
        T = {}
        for t in tools:
            T[t['key']] = make_tool(t, notes)
        done.append('%d tools: %s' % (len(tools), ', '.join('T%d' % t['number'] for t in tools)))
        tool_data = {t['key']: t for t in tools}

        # ---- operations
        made = []
        for o in ops:
            td = tool_data[o['tool']]
            faces = tap_faces if o.get('holes') == 'tap' else ubolt_faces if o.get('holes') == 'ubolt' else None
            if faces is not None and not faces:
                notes.append('%s: no matching holes found, skipped.' % o['name'])
                continue
            op_in = setup.operations.createInput(o['strategy'])
            op_in.tool = T[o['tool']]
            op_in.displayName = o['name']
            p = op_in.parameters
            setp(p, 'tool_spindleSpeed', '%d rpm' % td['rpm'], notes, o['name'] + ' rpm')
            setp(p, 'tool_feedCutting', '%.2f in/min' % td['feed'], notes, o['name'] + ' feed')
            setp(p, 'tool_feedPlunge', '%.2f in/min' % td.get('plunge', td['feed']), None)
            setp(p, 'tool_coolant', "'flood'", None)
            if o['tool'] == 'endmill':
                setp(p, 'tool_rampAngle', '3 deg', notes, o['name'] + ' ramp angle')   # 0 = no limit = near plunge

            if o['strategy'] == 'drill':
                setp(p, 'cycleType', "'%s'" % o['cycle'], notes, o['name'] + ' cycle')
                try:
                    p.itemByName('holeFaces').value.value = faces
                except:
                    notes.append('%s: pick the holes in the Geometry tab by hand.' % o['name'])
                if 'depth_from_top' in o:
                    setp(p, 'bottomHeight_mode', "'from hole top'", notes, 'spot depth reference')
                    setp(p, 'bottomHeight_offset', '-%.3f in' % o['depth_from_top'], notes, 'spot depth')
                    setp(p, 'drillTipThroughBottom', 'false', None)
                else:
                    if o['cycle'] == 'chip-breaking':
                        setp(p, 'incrementalDepth', '%.3f in' % o['peck'], notes, 'peck depth')
                        setp(p, 'drillTipThroughBottom', 'true', None)
                        setp(p, 'breakThroughDepth', '%.3f in' % o['through'], None)
                    else:
                        setp(p, 'bottomHeight_offset', '-%.3f in' % o['through'], notes, 'tap depth')
            elif o['strategy'] == 'bore':
                try:
                    p.itemByName('circularFaces').value.value = faces
                except:
                    notes.append('%s: pick the U-bolt holes in the Geometry tab by hand.' % o['name'])
                setp(p, 'threadPitch', '%.4f in' % o['pitch'], notes, 'helical pitch')
                setp(p, 'bottomHeight_offset', '-%.3f in' % o['through'], None)
            elif o['strategy'] == 'contour2d':
                try:
                    cc = p.itemByName('contours').value
                    sels = cc.getCurveSelections()
                    fs = sels.createNewFaceContourSelection()
                    fs.inputGeometry = [bot]
                    try:
                        fs.loopType = adsk.cam.LoopTypes.OnlyOutsideLoops
                    except:
                        pass
                    cc.applyCurveSelections(sels)
                except:
                    notes.append('Profile: pick the bottom outside edge in the Geometry tab by hand.')
                setp(p, 'bottomHeight_offset', '-%.3f in' % o['through'], None)
                setp(p, 'doMultipleDepths', 'true', notes, 'multiple depths')
                setp(p, 'maximumStepdown', '%.4f in' % o['stepdown'], notes, 'stepdown')
                if setp(p, 'group_tabs', 'true', notes, 'tabs'):
                    setp(p, 'tabShape', "'rectangular'", None)
                    setp(p, 'tabWidth', '%.3f in' % o['tab_w'], notes, 'tab width')
                    setp(p, 'tabHeight', '%.3f in' % o['tab_h'], notes, 'tab height')
                    setp(p, 'tabPositioning', "'distance'", None)
                    setp(p, 'tabDistance', '%.2f in' % o['tab_spacing'], None)
            setp(p, 'clearanceHeight_offset', '0.6 in', None)
            setp(p, 'retractHeight_offset', '0.2 in', None)
            op = setup.operations.add(op_in)
            made.append((o, op))
        done.append('%d operations' % len(made))

        # ---- generate
        prog = ui.createProgressDialog()
        prog.isCancelButtonShown = False
        prog.show(TITLE, 'Generating toolpaths...', 0, 100)
        fut = cam.generateToolpath(setup)
        while not fut.isGenerationCompleted:
            adsk.doEvents()
        prog.hide()
        good = [(o, op) for o, op in made if op.hasToolpath]
        for o, op in made:
            if not op.hasToolpath:
                notes.append('%s did not generate - open it and read its warning.' % o['name'])
        done.append('%d of %d toolpaths generated' % (len(good), len(made)))

        # ---- post: one program per tool
        mdef = planner.MACHINES[machine]
        post, post_name = find_post(mdef['post'], notes)
        out_dir = ''
        if post and good:
            out_dir = os.path.join(HERE, 'G-code').replace('\\', '/')
            os.makedirs(out_dir, exist_ok=True)
            by_tool = {}
            for o, op in good:
                by_tool.setdefault(tool_data[o['tool']]['number'], []).append(op)
            files = []
            for i, (tn, op_list) in enumerate(sorted(by_tool.items())):
                pnum = mdef['first_program'] + i
                fname = '%d_T%d' % (pnum, tn)
                nc_in = cam.ncPrograms.createInput()
                nc_in.displayName = fname
                ncp = nc_in.parameters
                setp(ncp, 'nc_program_filename', "'%s'" % fname, notes, 'NC filename')
                setp(ncp, 'nc_program_name', "'%d'" % pnum, None)
                setp(ncp, 'nc_program_output_folder', "'%s'" % out_dir, notes, 'NC output folder')
                setp(ncp, 'nc_program_openInEditor', 'false', None)
                nc_in.operations = op_list
                program = cam.ncPrograms.add(nc_in)
                program.postConfiguration = post
                # the program number only sticks once the NC program exists
                setp(program.parameters, 'nc_program_name', "'%d'" % pnum, notes, 'program number O%d' % pnum)
                if tn == 3 and mdef['rigid_tap']:
                    try:
                        pp = program.postParameters
                        for nm in ('useRigidTapping', 'builtin_useRigidTapping'):
                            if pp.itemByName(nm):
                                pp.itemByName(nm).expression = "'yes'"
                                break
                        program.updatePostParameters(pp)
                    except:
                        notes.append('Turn on rigid tapping in the post properties for %s.' % fname)
                program.postProcess(adsk.cam.NCProgramPostProcessOptions.create())
                files.append(fname)
            done.append('Posted with "%s": %s' % (post_name, ', '.join(files)))

        msg = 'Done:\n- ' + '\n- '.join(done)
        if out_dir:
            msg += '\n\nG-code folder:\n' + out_dir
        if notes:
            msg += '\n\nCheck:\n- ' + '\n- '.join(notes)
        msg += ('\n\nBefore cutting: right-click the setup > Simulate, prove out with the '
                'feed override low, and set the part on parallels clear of the through holes and profile.')
        ui.messageBox(msg, TITLE)
    except:
        if ui:
            ui.messageBox('PartPilot CAM stopped after: %s\n\n%s' % (', '.join(done) or 'nothing',
                                                                      traceback.format_exc()), TITLE)
