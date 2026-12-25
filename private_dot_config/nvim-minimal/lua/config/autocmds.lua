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
