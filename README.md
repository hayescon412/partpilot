# PartPilot

**Describe a part in plain English. Get a checked, parametric Autodesk Fusion model.**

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

## Design choice: templates, not freeform geometry
The language side only fills in a spec. Tested, parametric builders make the geometry. That keeps every part reliable and editable, the way a real shop would want to deploy AI in CAD.

## Run it
1. In Fusion, start a new design and press **Shift + S**.
2. **Scripts > +**, pick the `PartPilot_TubeMount` folder, then **Run**.
3. Describe the bracket, review the checks, and click **Yes** to build.

## Roadmap
- [x] Tube mount plate: spec, engineering checks, parametric model
- [ ] Claude as the language layer (the current text reader is rule-based)
- [ ] Automatic CAM for a Haas VF-4: spot drill, drill, rigid tap, bore, profile with tabs, post to G-code
- [ ] More part families: L-brackets, mounting plates, spacers
- [ ] Auto-generated drawing / spec sheet

## Built with
Python, Autodesk Fusion API

## License
MIT
