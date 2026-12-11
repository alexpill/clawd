{
  description = "Clawd desk buddy : ESP32-C3 Super Mini + écran ST7789, via arduino-cli";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs = { self, nixpkgs }:
    let
      systems = [ "x86_64-linux" "aarch64-linux" "x86_64-darwin" "aarch64-darwin" ];
      forAll = f: nixpkgs.lib.genAttrs systems (s: f nixpkgs.legacyPackages.${s});

      # L'outil `clawd` (setup, service en fond, réglages…)
      mkClawd = pkgs: pkgs.python3Packages.buildPythonApplication {
        pname = "clawd";
        version = "0.2.0";
        pyproject = true;
        src = ./bridge;
        build-system = [ pkgs.python3Packages.setuptools ];
        dependencies = with pkgs.python3Packages; [ pyserial bleak ];
        meta = {
          description = "Clawd, le compagnon de bureau de Claude Code";
          mainProgram = "clawd";
        };
      };
    in
    {
      packages = forAll (pkgs: rec {
        clawd = mkClawd pkgs;
        default = clawd;
      });

      apps = forAll (pkgs: {
        default = { type = "app"; program = "${mkClawd pkgs}/bin/clawd"; };
      });

      # home-manager : `imports = [ clawd.homeManagerModules.default ];`
      # puis `services.clawd.enable = true;`. L'appairage reste `clawd setup`.
      homeManagerModules.default = { config, lib, pkgs, ... }:
        let
          cfg = config.services.clawd;
          exe = "${cfg.package}/bin/clawd";
        in
        {
          options.services.clawd = {
            enable = lib.mkEnableOption "Clawd, le compagnon de bureau de Claude Code";
            package = lib.mkOption {
              type = lib.types.package;
              default = mkClawd pkgs;
              description = "Paquet clawd à utiliser.";
            };
          };
          config = lib.mkIf cfg.enable (lib.mkMerge [
            { home.packages = [ cfg.package ]; }
            (lib.mkIf pkgs.stdenv.hostPlatform.isLinux {
              systemd.user.services.clawd = {
                Unit.Description = "Clawd, compagnon de bureau pour Claude Code";
                Service = {
                  ExecStart = "${exe} run";
                  Restart = "always";
                  RestartSec = 5;
                  Environment = [ "CLAWD_MANAGED_BY=nix" ];
                };
                Install.WantedBy = [ "default.target" ];
              };
            })
            (lib.mkIf pkgs.stdenv.hostPlatform.isDarwin {
              launchd.agents.clawd = {
                enable = true;
                config = {
                  Label = "fr.clawd.agent";
                  ProgramArguments = [ exe "run" ];
                  RunAtLoad = true;
                  KeepAlive = true;
                  EnvironmentVariables.CLAWD_MANAGED_BY = "nix";
                  StandardErrorPath = "${config.home.homeDirectory}/Library/Logs/clawd.log";
                };
              };
            })
          ]);
        };

      devShells = forAll (pkgs:
        let
          # Port série : $PORT si défini, sinon le premier ESP trouvé
          clawd-port = pkgs.writeShellScriptBin "clawd-port" ''
            if [ -n "''${PORT:-}" ]; then echo "$PORT"; exit 0; fi
            for p in /dev/ttyACM* /dev/ttyUSB* /dev/cu.usbmodem*; do
              [ -e "$p" ] && { echo "$p"; exit 0; }
            done
            echo "Aucun ESP32 détecté. Branche-le (câble data !) ou passe PORT=/dev/..." >&2
            exit 1
          '';

          clawd-setup = pkgs.writeShellScriptBin "clawd-setup" ''
            set -euo pipefail
            arduino-cli core update-index
            arduino-cli core install esp32:esp32
            arduino-cli lib install "Adafruit ST7735 and ST7789 Library" "Adafruit GFX Library" "NimBLE-Arduino"
            echo "Prêt. Lance : clawd-flash"
          '';

          clawd-build = pkgs.writeShellScriptBin "clawd-build" ''
            set -euo pipefail
            sketch="$CLAWD_ROOT/sketches/''${1:-clawd_test}"
            arduino-cli compile --fqbn "$FQBN" --build-path "$CLAWD_ROOT/.build/$(basename "$sketch")" "$sketch"
          '';

          clawd-flash = pkgs.writeShellScriptBin "clawd-flash" ''
            set -euo pipefail
            name="''${1:-clawd_test}"
            sketch="$CLAWD_ROOT/sketches/$name"
            port="$(clawd-port)"
            clawd-build "$name"
            echo "Téléversement sur $port…"
            arduino-cli upload --fqbn "$FQBN" -p "$port" --input-dir "$CLAWD_ROOT/.build/$name" "$sketch"
          '';

          clawd-monitor = pkgs.writeShellScriptBin "clawd-monitor" ''
            exec arduino-cli monitor -p "$(clawd-port)" -c baudrate=115200
          '';

          # Version de dev : lance le code du dépôt tel quel (pas besoin de rebuild)
          clawd = pkgs.writeShellScriptBin "clawd" ''
            export PYTHONPATH="$CLAWD_ROOT/bridge''${PYTHONPATH:+:$PYTHONPATH}"
            exec python3 -m clawd "$@"
          '';

          tools = [
            pkgs.arduino-cli
            (pkgs.python3.withPackages (p: [ p.pyserial p.bleak ]))
            clawd-port clawd-setup clawd-build clawd-flash clawd-monitor clawd
          ];

          hook = ''
            export CLAWD_ROOT="$PWD"
            export ARDUINO_DIRECTORIES_DATA="$PWD/.arduino/data"
            export ARDUINO_DIRECTORIES_DOWNLOADS="$PWD/.arduino/staging"
            export ARDUINO_DIRECTORIES_USER="$PWD/.arduino/user"
            export ARDUINO_BOARD_MANAGER_ADDITIONAL_URLS="https://espressif.github.io/arduino-esp32/package_esp32_index.json"
            export ARDUINO_UPDATER_ENABLE_NOTIFICATION=false
            export FQBN="esp32:esp32:esp32c3:CDCOnBoot=cdc"
            echo "🦀 Clawd shell : clawd-setup (1re fois) · clawd-flash [sketch] · clawd-monitor · clawd"
          '';
        in
        {
          # Linux : environnement FHS, car le core esp32 télécharge des binaires
          # (compilateur RISC-V, esptool) qui ne tournent pas tels quels sur NixOS.
          default =
            if pkgs.stdenv.hostPlatform.isLinux then
              (pkgs.buildFHSEnv {
                name = "clawd";
                targetPkgs = p: tools ++ (with p; [ zlib libusb1 udev stdenv.cc.cc.lib ncurses ]);
                profile = hook;
              }).env
            else
              pkgs.mkShell { packages = tools; shellHook = hook; };
        });
    };
}
