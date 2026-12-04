-- leader must be set before lazy.nvim loads any plugin keymaps
vim.g.mapleader = " "
vim.g.maplocalleader = "\\"

require("config.options")
require("config.keymaps")
require("config.autocmds")
require("config.statusline").setup()
require("config.leader_cheatsheet").setup()
require("config.lazy")
