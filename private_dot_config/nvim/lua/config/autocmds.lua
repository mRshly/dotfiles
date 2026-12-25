-- Autocmds are automatically loaded on the VeryLazy event
-- Default autocmds that are always set: https://github.com/LazyVim/LazyVim/blob/main/lua/lazyvim/config/autocmds.lua
--
-- Add any additional autocmds here
-- with `vim.api.nvim_create_autocmd`
--
-- Or remove existing autocmds by their group name (which is prefixed with `lazyvim_` for the defaults)
-- e.g. vim.api.nvim_del_augroup_by_name("lazyvim_wrap_spell")

if vim.fn.has("mac") == 1 and vim.fn.executable("macism") == 1 then
  vim.api.nvim_create_autocmd("ModeChanged", {
    group = vim.api.nvim_create_augroup("NormalModeInputSource", { clear = true }),
    pattern = "*:n",
    desc = "Switch to Kawasemi Roman when entering Normal mode",
    callback = function()
      vim.system({ "macism", "jp.monokakido.inputmethod.Kawasemi4.Roman" })
    end,
  })
end
