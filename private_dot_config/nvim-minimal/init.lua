-- leader must be set before any <leader> mapping is defined
vim.g.mapleader = " "
vim.g.maplocalleader = "\\"

require("config.options")
require("config.keymaps")
require("config.autocmds")
require("config.statusline").setup()
require("config.leader_cheatsheet").setup()
require("plugins.colorscheme")
require("plugins.noice")
require("plugins.which-key")
