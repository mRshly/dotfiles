-- Floating cmdline and fading messages (Phase 1).
-- noice attaches to the ext_cmdline / ext_messages UI events via vim.ui_attach and
-- draws them in its own windows: the same mechanism as Neovim 0.12's experimental
-- ui2, which cannot float the cmdline yet. Only one of them can own those events.
-- Scope is deliberately limited to cmdline + messages; LSP hover/signature/progress
-- are left to core until Phase 4 compares the options.
return {
  {
    "folke/noice.nvim",
    event = "VeryLazy",
    dependencies = { "MunifTanjim/nui.nvim" },
    opts = {
      cmdline = { view = "cmdline_popup" },
      messages = {
        view = "mini", -- bottom-right, disappears after a timeout; review with :Noice
        view_error = "mini",
        view_warn = "mini",
      },
      notify = { view = "mini" },
      lsp = {
        progress = { enabled = false },
        hover = { enabled = false },
        signature = { enabled = false },
        message = { enabled = false },
      },
      presets = {
        long_message_to_split = true, -- long output goes to a split instead of a popup
      },
    },
  },
}
