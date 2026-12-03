# PartPilot

**Describe a part in plain English. Get a checked, parametric Autodesk Fusion model, then G-code.**

PartPilot is my AI-to-CAD/CAM project: the goal is "sentence in, part and G-code out." The first part family is a **tube mount plate**, a flat aluminum bracket that clamps to round tube with a standard U-bolt and carries tapped holes for whatever you're mounting.

![Tube mount plate built by PartPilot in Fusion](docs/tube-mount-plate.png)

## How it works
1. **Describe it:** *"bracket to mount a scanner guard on a 2-inch tube, 1/4-inch plate, two bolt holes"*
2. **Spec:** the request becomes a spec, and PartPilot fills in the rest from shop standards: U-bolt size for the tube, clearance holes, tap drill, plate size rounded up to 1/8 in.
3. **Engineering checks:** before anything is built, it checks hole edge distance (1.5x diameter rule), holes running into each other, thread engagement in the plate, and warns that through-tapped screws must not hit the tube.
4. **Parametric model:** it builds real Fusion features (sketches, extrude, fillets, holes, cosmetic threads), all driven by named user parameters. Change `pp_tube_od` from 2 in to 2.5 in and the U-bolt holes move on their own.

Example of what it reads back before building:
```
Tube mount plate 4.000 x 3.625 x 0.250 in, 6061-T6 aluminum
For 2.000 in OD tube, 0.375 in U-bolt (holes 0.406 in at 2.3750 in centers)
2 x 1/4-20 tapped mount holes at 3.000 in centers
```

5. **CAM and G-code:** a second script reads the finished part and builds the whole machining job: a setup with stock and work zero, four tools with feeds and speeds worked out from the material and the machine's spindle limit, five toolpaths, and one posted program per tool.

What the CAM step plans for the default plate on a Haas VF-4 in 6061:
```
T1  1/2" 90 deg spot drill        3050 rpm     6.1 ipm
T2  #7 (0.2010) drill             4750 rpm    19.1 ipm   chip-breaking peck
T3  1/4-20 tap                     760 rpm    38.0 ipm   rigid tap (G84)
T4  1/4" 3FL carbide end mill     8100 rpm    48.6 ipm   helical bore + profile with tabs
-> O1001-O1004, one program per tool
```
Machines are just a spindle limit plus the words that find the right post, so the same job posts for Haas, Fanuc, Heidenhain or Grbl. Steel parts get slower speeds automatically.

## Design choice: templates, not freeform geometry
The language side only fills in a spec. Tested, parametric builders make the geometry. That keeps every part reliable and editable, the way a real shop would want to deploy AI in CAD.

## Run it
1. In Fusion, start a new design and press **Shift + S**.
2. **Scripts > +**, pick the `PartPilot_TubeMount` folder, then **Run**.
3. Describe the bracket, review the checks, and click **Yes** to build.
4. For G-code: run `PartPilot_CAM` the same way, pick the machine, and review the plan. Programs land in `PartPilot_CAM/G-code`. Simulate and prove out before cutting.

## Roadmap
- [x] Tube mount plate: spec, engineering checks, parametric model
- [ ] Claude as the language layer (the current text reader is rule-based)
- [x] Automatic CAM for a Haas VF-4: spot drill, drill, rigid tap, helical bore, profile with tabs, one program per tool
- [ ] Read the feeds and speeds from a shop tool library instead of built-in tables
- [ ] More part families: L-brackets, mounting plates, spacers
- [ ] Auto-generated drawing / spec sheet

## Built with
Python, Autodesk Fusion API

## License
MIT
