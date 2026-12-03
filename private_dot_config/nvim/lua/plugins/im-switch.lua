return {
  {
    "drop-stones/im-switch.nvim",
    enabled = vim.fn.has("mac") == 1,
    event = { "InsertEnter", "CmdlineEnter" },
    opts = {
      mode = "fixed",
      macos = { default_im = "com.apple.keylayout.ABC" },
    },
  },
}
