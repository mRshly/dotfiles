return {
  {
    "drop-stones/im-switch.nvim",
    enabled = vim.fn.has("mac") == 1,
    event = { "InsertEnter", "CmdlineEnter" },
    opts = {
      mode = "fixed",
      macos = { default_im = "jp.monokakido.inputmethod.Kawasemi4.Roman" },
    },
  },
}
