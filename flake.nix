{
  description = "Clawd, a desk buddy for Claude Code: ESP32-C3 Super Mini + ST7789 screen";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs = { self, nixpkgs }:
    let
      systems = [ "x86_64-linux" "aarch64-linux" "x86_64-darwin" "aarch64-darwin" ];
      forAll = f: nixpkgs.lib.genAttrs systems (s: f nixpkgs.legacyPackages.${s});

      # The `clawd` tool (setup, background service, settings…)
      mkClawd = pkgs: pkgs.python3Packages.buildPythonApplication {
        pname = "clawd";
        version = "0.2.0";
        pyproject = true;
        src = ./bridge;
        build-system = [ pkgs.python3Packages.setuptools ];
        dependencies = with pkgs.python3Packages; [ pyserial bleak ];
        meta = {
          description = "Clawd, the desk buddy for Claude Code";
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

      # home-manager: `imports = [ clawd.homeManagerModules.default ];`
      # then `services.clawd.enable = true;`. Pairing is still `clawd setup`.
      homeManagerModules.default = { config, lib, pkgs, ... }:
        let
          cfg = config.services.clawd;
          exe = "${cfg.package}/bin/clawd";
        in
        {
          options.services.clawd = {
            enable = lib.mkEnableOption "Clawd, the desk buddy for Claude Code";
            package = lib.mkOption {
              type = lib.types.package;
              default = mkClawd pkgs;
              description = "The clawd package to use.";
            };
          };
          config = lib.mkIf cfg.enable (lib.mkMerge [
            { home.packages = [ cfg.package ]; }
            (lib.mkIf pkgs.stdenv.hostPlatform.isLinux {
              systemd.user.services.clawd = {
                Unit.Description = "Clawd, desk buddy for Claude Code";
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
          # Serial port: $PORT if set, otherwise the first ESP found
          clawd-port = pkgs.writeShellScriptBin "clawd-port" ''
            if [ -n "''${PORT:-}" ]; then echo "$PORT"; exit 0; fi
            for p in /dev/ttyACM* /dev/ttyUSB* /dev/cu.usbmodem*; do
              [ -e "$p" ] && { echo "$p"; exit 0; }
            done
            echo "No ESP32 found. Plug it in (with a data cable!) or set PORT=/dev/..." >&2
            exit 1
          '';

          clawd-setup = pkgs.writeShellScriptBin "clawd-setup" ''
            set -euo pipefail
            arduino-cli core update-index
            arduino-cli core install esp32:esp32
            arduino-cli lib install "Adafruit ST7735 and ST7789 Library" "Adafruit GFX Library" "NimBLE-Arduino"
            echo "Ready. Now run: clawd-flash clawd"
          '';

          clawd-build = pkgs.writeShellScriptBin "clawd-build" ''
            set -euo pipefail
            sketch="$CLAWD_ROOT/sketches/''${1:-clawd}"
            arduino-cli compile --fqbn "$FQBN" --build-path "$CLAWD_ROOT/.build/$(basename "$sketch")" "$sketch"
          '';

          clawd-flash = pkgs.writeShellScriptBin "clawd-flash" ''
            set -euo pipefail
            name="''${1:-clawd}"
            sketch="$CLAWD_ROOT/sketches/$name"
            port="$(clawd-port)"
            clawd-build "$name"
            echo "Uploading to $port…"
            arduino-cli upload --fqbn "$FQBN" -p "$port" --input-dir "$CLAWD_ROOT/.build/$name" "$sketch"
          '';

          clawd-monitor = pkgs.writeShellScriptBin "clawd-monitor" ''
            exec arduino-cli monitor -p "$(clawd-port)" -c baudrate=115200
          '';

          # Dev version: runs the repo's code as is (no rebuild needed)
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
            export FQBN="esp32:esp32:esp32c3:CDCOnBoot=cdc,PartitionScheme=huge_app"  # Wi-Fi (touch) + BLE need more than 1.25 MB
            echo "🦀 Clawd shell: clawd-setup (first time) · clawd-flash [sketch] · clawd-monitor · clawd"
          '';
        in
        {
          # Linux: an FHS environment, because the esp32 core downloads binaries
          # (RISC-V compiler, esptool) that don't run as is on NixOS.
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
