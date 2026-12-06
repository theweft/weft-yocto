{
  description = "weft-yocto: Yocto layer and end-to-end tests of weft's A/B OS updates";

  # The build itself runs in kas-container (Docker); this shell has the test harness's tools.
  inputs.nixpkgs.url = "github:NixOS/nixpkgs/55bfb4d7437bd4e09ab7cba58a43bd68eb310044";

  outputs =
    { nixpkgs, ... }:
    let
      systems = [ "x86_64-linux" "aarch64-linux" ];
      each = f: nixpkgs.lib.genAttrs systems (s: f nixpkgs.legacyPackages.${s});
    in
    {
      devShells = each (pkgs: {
        default = pkgs.mkShell {
          packages = with pkgs; [ qemu python3 e2fsprogs just reuse typos cpio openssl util-linux ];
        };
      });
    };
}
