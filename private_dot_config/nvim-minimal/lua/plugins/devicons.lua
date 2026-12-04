-- File icons (Phase 1). Chosen over mini.icons for its logo-style glyphs.
-- Needs a recent "Symbols Nerd Font Mono" (installed via nix-darwin fonts.packages);
-- the copy bundled with WezTerm lacks newer glyphs such as css (U+E6B8).
-- which-key picks it up automatically; the statusline requires it on demand.
return {
  {
    "nvim-tree/nvim-web-devicons",
    lazy = true,
    opts = {},
  },
}
