# PartPilot - describe a tube mount bracket in plain English, get a checked,
# parametric Fusion model. Run from Shift+S > Scripts.
import adsk.core, adsk.fusion, traceback, os, sys, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import importlib, partpilot_core as core
importlib.reload(core)

TITLE = 'PartPilot'


def num(t):
    t = t.strip()
    if '/' in t:
        a, b = t.split('/')
        return float(a) / float(b)
    return float(t)


def parse(text):
    """Very small offline parser. The AI version replaces this with Claude."""
    s = {}
    t = text.lower().replace('-inch', ' in').replace('inch', 'in').replace('"', ' in')
    n = r'(\d+\s*/\s*\d+|\d*\.?\d+)'
    m = re.search(n + r'\s*in\w*\s*(?:od\s*)?(?:round\s*)?(?:tube|pipe|post)', t)
    if m:
        s['tube_od'] = num(m.group(1).replace(' ', ''))
    m = re.search(n + r'\s*in\w*\s*(?:thick\s*)?plate', t)
    if m:
        s['plate_t'] = num(m.group(1).replace(' ', ''))
    for th in ('#10-24', '1/4-20', '5/16-18', '3/8-16'):
        if th in t:
            s['mount_thread'] = th
    return s


def run(context):
    ui = None
    try:
        app = adsk.core.Application.get()
        ui = app.userInterface
        design = adsk.fusion.Design.cast(app.activeProduct)
        if not design:
            ui.messageBox('Open a design first.', TITLE)
            return
        text, cancelled = ui.inputBox('Describe the bracket:', TITLE,
                                      'bracket to mount a scanner guard on a 2-inch tube, 1/4-inch plate, two bolt holes')
        if cancelled:
            return
        spec = core.complete(parse(text))
        errors, warnings = core.check(spec)
        msg = 'I read that as:\n' + core.summary(spec)
        if errors:
            ui.messageBox(msg + '\n\nCan\'t build it yet:\n- ' + '\n- '.join(errors), TITLE)
            return
        if warnings:
            msg += '\n\nEngineering notes:\n- ' + '\n- '.join(warnings)
        if ui.messageBox(msg + '\n\nBuild it?', TITLE, adsk.core.MessageBoxButtonTypes.YesNoButtonType) \
                != adsk.core.DialogResults.DialogYes:
            return
        comp, body, note = core.build(design, spec, app)
        app.activeViewport.fit()
        ui.messageBox('Built "%s".\nChange it anytime: Modify > Change Parameters (pp_ names).%s'
                      % (comp.name, ('\n' + note) if note else ''), TITLE)
    except:
        if ui:
            ui.messageBox('Something went wrong:\n' + traceback.format_exc(), TITLE)
