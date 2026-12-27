The external modal program's staging, preparation and call checks are available in
`pyflightstream.fsi.modal_interface`. The API reference also lists
`pyflightstream.cases.ports` and `pyflightstream.workspace.structural_programs`.
ModalProgram records steady fluid density in kg/m^3. migration: use `density_kg_m3` when
updating a model copy. Existing manifests and the `density` attribute remain readable.
