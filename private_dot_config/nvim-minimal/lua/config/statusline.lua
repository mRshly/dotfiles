-- Hand-written statusline (Phase 1).
-- 'statusline' is re-evaluated on every redraw via `%!`, so render() must be cheap:
-- anything slow (e.g. calling git) is computed elsewhere and cached in vim.b.
local M = {}

---------------------------------------------------------------------------
-- Mode
---------------------------------------------------------------------------

-- mode() returns short codes; map them to a label and a highlight group.
local modes = {
  n = { "NORMAL", "StlModeNormal" },
  no = { "O-PENDING", "StlModeNormal" },
  i = { "INSERT", "StlModeInsert" },
  v = { "VISUAL", "StlModeVisual" },
  V = { "V-LINE", "StlModeVisual" },
  ["\22"] = { "V-BLOCK", "StlModeVisual" }, -- <C-v>
  s = { "SELECT", "StlModeVisual" },
  S = { "S-LINE", "StlModeVisual" },
  R = { "REPLACE", "StlModeReplace" },
  c = { "COMMAND", "StlModeCommand" },
  t = { "TERMINAL", "StlModeCommand" },
}

local function mode()
  local m = vim.api.nvim_get_mode().mode
  local entry = modes[m] or modes[m:sub(1, 1)] or { m, "StlModeNormal" }
  return string.format("%%#%s# %s %%*", entry[2], entry[1])
end

---------------------------------------------------------------------------
-- Git (repository + branch), fetched asynchronously and cached per buffer
---------------------------------------------------------------------------

local function set_git(buf, info)
  if vim.api.nvim_buf_is_valid(buf) then
    vim.b[buf].stl_git = info
    vim.cmd.redrawstatus()
  end
end

-- Run git and wait for it *without blocking the UI*: must be called inside a coroutine.
-- The coroutine yields here and is resumed from vim.system's exit callback. That
-- callback runs outside the main loop, where most of the API is off-limits, so the
-- resume goes through vim.schedule: code after `run()` is back on the main loop.
local function run(dir, ...)
  local co = coroutine.running()
  vim.system({ "git", "-C", dir, ... }, { text = true }, function(res)
    vim.schedule(function()
      coroutine.resume(co, res)
    end)
  end)
  return coroutine.yield()
end

-- Repository name from a remote URL: "git@github.com:me/dotfiles.git" -> "dotfiles".
-- Prefers "origin", else the first remote; nil when the repo has no remote.
local function remote_name(config_output)
  local urls = {}
  for remote, url in config_output:gmatch("remote%.(%S+)%.url (%S+)") do
    urls[remote] = urls[remote] or url
    urls[1] = urls[1] or url
  end
  local url = urls.origin or urls[1]
  return url and url:gsub("/+$", ""):gsub("%.git$", ""):match("([^/:]+)$")
end

function M.update_git(buf)
  if vim.bo[buf].buftype ~= "" then
    return -- help, terminal, quickfix, plugin windows...
  end
  local name = vim.api.nvim_buf_get_name(buf)
  local dir = name ~= "" and vim.fs.dirname(name) or vim.fn.getcwd()
  if not vim.uv.fs_stat(dir) then
    dir = vim.fn.getcwd() -- new file in a directory that doesn't exist yet
  end

  coroutine.wrap(function()
    -- One rev-parse gives:
    --   1. --git-common-dir  shared .git dir (its parent is the main checkout, even
    --                        from inside a worktree, where .git is just a file)
    --   2. --show-toplevel   root of this checkout (differs from 1's parent in a worktree)
    --   3. --abbrev-ref HEAD branch name, or the literal "HEAD" when detached
    local res = run(dir, "rev-parse", "--path-format=absolute", "--git-common-dir", "--show-toplevel", "--abbrev-ref", "HEAD")
    if res.code ~= 0 then
      return set_git(buf, nil) -- not inside a repository
    end
    local common, toplevel, ref = unpack(vim.split(vim.trim(res.stdout), "\n"))
    local main_root = vim.fs.dirname(common)

    if ref == "HEAD" then -- detached: show the short SHA instead
      local sha = run(dir, "rev-parse", "--short", "HEAD")
      ref = sha.code == 0 and ("@" .. vim.trim(sha.stdout)) or "detached"
    end

    local remotes = run(dir, "config", "--get-regexp", [[^remote\..*\.url$]]) -- exit 1 when none
    local remote = remotes.code == 0 and remote_name(remotes.stdout) or nil

    set_git(buf, {
      repo = remote or vim.fs.basename(main_root), -- local-only repo: fall back to the dir name
      has_remote = remote ~= nil,
      worktree = toplevel ~= main_root and vim.fs.basename(toplevel) or nil,
      branch = ref,
    })
  end)()
end

local function git(buf)
  local info = vim.b[buf].stl_git
  if not info then
    return ""
  end
  local icon = info.has_remote and "\u{f401}" or "\u{f07b}" -- repo / folder (local only)
  local parts = { string.format("%%#StlGit# %s %s ", icon, info.repo) }
  if info.worktree then
    -- A separately coloured block with a tree glyph, shown only inside a worktree.
    parts[#parts + 1] = string.format("%%#StlWorktree# \u{f1bb} %s ", info.worktree)
  end
  parts[#parts + 1] = string.format("%%#StlGit# \u{e0a0} %s %%*", info.branch)
  return table.concat(parts)
end

---------------------------------------------------------------------------
-- File path and type
---------------------------------------------------------------------------

-- Path relative to cwd (or ~), shortened only as much as needed to fit.
-- pathshorten() never touches the last component, so the file name stays intact.
local function path(winid, buf)
  local name = vim.api.nvim_buf_get_name(buf)
  if name == "" then
    return "[No Name]"
  end
  local rel = vim.fn.fnamemodify(name, ":~:.")
  local budget = math.floor(vim.api.nvim_win_get_width(winid) * 0.4)
  for _, len in ipairs({ 0, 3, 1 }) do -- 0 = no shortening
    local p = len == 0 and rel or vim.fn.pathshorten(rel, len)
    if #p <= budget or len == 1 then
      return p
    end
  end
end

-- Icons come from nvim-web-devicons (nix/home/programs/nvim-minimal.nix); it replaced a
-- hand-written table of 20 filetypes. Its highlight groups (DevIconLua, ...) only
-- set a foreground, which would drop the statusline background, so each one is
-- combined with StatusLine's background into a cached StlIcon* group.
local icon_hl = {}

local function statusline_hl(group)
  if not icon_hl[group] then
    local fg = vim.api.nvim_get_hl(0, { name = group, link = false }).fg
    local bg = vim.api.nvim_get_hl(0, { name = "StatusLine", link = false }).bg
    icon_hl[group] = "Stl" .. group
    vim.api.nvim_set_hl(0, icon_hl[group], { fg = fg, bg = bg })
  end
  return icon_hl[group]
end

local function filetype(buf)
  local ft = vim.bo[buf].filetype
  local name = vim.api.nvim_buf_get_name(buf)
  local ext = vim.fn.fnamemodify(name, ":e")
  local label = ft ~= "" and ft or ext -- e.g. *.log has no filetype
  if label == "" then
    return ""
  end
  local ok, devicons = pcall(require, "nvim-web-devicons")
  if not ok then
    return label
  end
  -- By file name first (Makefile, .gitignore, *.log), then by filetype.
  local icon, group = devicons.get_icon(vim.fs.basename(name), ext)
  if not icon then
    icon, group = devicons.get_icon_by_filetype(ft, { default = true })
  end
  return string.format("%%#%s#%s%%* %s", statusline_hl(group), icon, label)
end

---------------------------------------------------------------------------
-- Assemble
---------------------------------------------------------------------------

local function escape(s)
  return (s:gsub("%%", "%%%%")) -- '%' in user text must not be read as an item
end

function M.render()
  local winid = vim.g.statusline_winid
  local buf = vim.api.nvim_win_get_buf(winid)
  local active = winid == vim.api.nvim_get_current_win()
  return table.concat({
    active and mode() or "",
    active and git(buf) or "",
    " ",
    escape(path(winid, buf)),
    " %h%w%m%r",
    "%=",
    active and "%-10.S " or "", -- pending keys (needs showcmdloc=statusline)
    "%{% luaeval('vim.diagnostic.status()') %} ",
    filetype(buf),
    "  %l:%c %p%% ", -- %p = percentage through the file, like CTRL-G
  })
end

function M.setup()
  vim.o.showcmdloc = "statusline"
  vim.o.showmode = false -- the mode is shown in the statusline instead
  vim.o.statusline = "%!v:lua.require'config.statusline'.render()"

  -- A colorscheme change clears highlights: rebuild the combined icon groups.
  vim.api.nvim_create_autocmd("ColorScheme", {
    group = vim.api.nvim_create_augroup("StatuslineIcons", { clear = true }),
    callback = function()
      icon_hl = {}
    end,
  })

  vim.api.nvim_create_autocmd({ "BufEnter", "FocusGained", "DirChanged" }, {
    group = vim.api.nvim_create_augroup("StatuslineGit", { clear = true }),
    desc = "Refresh git info for the statusline",
    callback = function(ev)
      -- DirChanged/FocusGained carry no meaningful buffer; use the current one.
      M.update_git(ev.event == "BufEnter" and ev.buf or vim.api.nvim_get_current_buf())
    end,
  })
end

return M
