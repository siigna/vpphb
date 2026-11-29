{
  description = "Volvo/Polestar CMA harness box: schematic as code, checks, fab outputs";

  inputs.nixpkgs.url = "flake:nixpkgs";

  outputs = { self, nixpkgs }:
    let
      systems = [ "x86_64-linux" "aarch64-linux" "x86_64-darwin" "aarch64-darwin" ];
      forAll = f: nixpkgs.lib.genAttrs systems (s: f nixpkgs.legacyPackages.${s});
      # Shape from leaf-gw's flake (MIT, Stephen Bouche). SKiDL reads KiCad's
      # libraries through the KICAD9_* names.
      boardEnv = pkgs: {
        KICAD9_SYMBOL_DIR = "${pkgs.kicad-small.libraries.symbols}/share/kicad/symbols";
        KICAD9_FOOTPRINT_DIR = "${pkgs.kicad-small.libraries.footprints}/share/kicad/footprints";
      };
      boardPython = pkgs: pkgs.python313.withPackages (ps: [ ps.skidl ]);
      # kicad-cli, and `kicad-python`: pkgs.python3 with KiCad's pcbnew module (layout, port/tools)
      kicadTools = pkgs: [
        pkgs.kicad-small
        pkgs.freerouting
        pkgs.zip
        # manifold3d + numpy: the case's mesh edit (board/enclosure/notch_lid.py)
        (pkgs.writeShellScriptBin "kicad-python" ''
          export PYTHONPATH=${pkgs.kicad-small.src}/lib/${pkgs.python3.libPrefix}/site-packages''${PYTHONPATH:+:$PYTHONPATH}
          exec ${pkgs.python3.withPackages (ps: [ ps.manifold3d ps.numpy ])}/bin/python3 "$@"
        '')
      ];
    in {
      devShells = forAll (pkgs: {
        # Board design: `./board/check.sh`.
        # KICAD10_3DMODEL_DIR (~450 MB) only feeds layout/render.sh; the checks don't need it
        hardware = pkgs.mkShell ({ packages = [ (boardPython pkgs) ] ++ kicadTools pkgs; } // boardEnv pkgs // {
          KICAD10_3DMODEL_DIR = "${pkgs.kicad-small.libraries.packages3d}/share/kicad/3dmodels";
        });
        default = self.devShells.${pkgs.system}.hardware;
      });

      checks = forAll (pkgs: {
        # Schematic (SPEC.md phase 2): SKiDL ERC, out/ up to date, equivalence
        # with upstream + P1, P4-P8, P11-P14, safety-net, BOM, footprint and mutation tests.
        board-schematic = pkgs.runCommand "harness-box-board-schematic"
          ({ nativeBuildInputs = [ (boardPython pkgs) ] ++ kicadTools pkgs; } // boardEnv pkgs) ''
          cp -r ${./.} src && chmod -R u+w src
          HOME=$TMPDIR bash src/board/check.sh
          touch $out
        '';

        # Board layout (SPEC.md phase 3): DRC (every severity, unconnected),
        # parity, plane/return-via checks and their mutations, fab outputs
        # byte-identical, fab BOM = schematic BOM, CPL frame.
        board-layout = pkgs.runCommand "harness-box-board-layout"
          ({ nativeBuildInputs = [ (boardPython pkgs) ] ++ kicadTools pkgs; } // boardEnv pkgs) ''
          cp -r ${./.} src && chmod -R u+w src
          HOME=$TMPDIR bash src/board/check_layout.sh
          touch $out
        '';
      });
    };
}
