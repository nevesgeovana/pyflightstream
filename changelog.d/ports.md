Declare inlets and outlets in the OBJ boundaries file with one `[ports.<name>]`
table per surface. Run `pyfs-mesh mark-boundaries` to save them with the model.
Each matrix row must supply every declared velocity and any inlet profile it
selects. A setup containing `[[ports]]` now gives a migration example.
