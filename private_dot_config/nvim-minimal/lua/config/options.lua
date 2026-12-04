local opt = vim.opt

-- UI
opt.number = true
opt.relativenumber = true
opt.signcolumn = "yes"
opt.cursorline = true
opt.scrolloff = 4
opt.sidescrolloff = 8
opt.splitright = true
opt.splitbelow = true
opt.wrap = false
opt.list = true
opt.cmdheight = 0 -- cmdline floats (noice.nvim); no line reserved at the bottom

-- Indent
opt.expandtab = true
opt.shiftwidth = 2
opt.tabstop = 2
opt.shiftround = true
opt.smartindent = true

-- Search
opt.ignorecase = true
opt.smartcase = true
opt.inccommand = "split"

-- Behavior
opt.clipboard = "unnamedplus"
opt.undofile = true
opt.updatetime = 200
opt.timeoutlen = 300
opt.confirm = true
opt.completeopt = { "menu", "menuone", "noselect", "fuzzy" }
