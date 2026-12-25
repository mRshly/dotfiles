-- Record <leader> keymaps typed with a hesitation, then review them with :LeaderCheatsheet.
--
-- A key sequence that starts with <leader> in Normal mode counts once when it runs a
-- mapping and the gap between two adjacent keys exceeded `threshold_ms` at least once.
-- Sequences typed quickly, cancelled with <Esc>, or matching no mapping are not counted.
-- A recorded mapping is dropped from the list once it is typed quickly `forget_after`
-- times in a row; a hesitant run in between starts that streak over.
--
-- Keys are read with vim.on_key. Since Nvim 0.13 it skips keys consumed by getchar(), which
-- is how which-key reads them, so there vim.fn.getcharstr is observed as well. which-key
-- replays the finished sequence with feedkeys("t"), which on_key also sees, but the replay
-- arrives with no gaps and so is never counted.
local M = {}

local uv = vim.uv
local ESC = vim.keycode("<Esc>")

local opts = {
  threshold_ms = 800,
  forget_after = 3,
  file = vim.fn.stdpath("state") .. "/leader-cheatsheet.json",
}

---@type table<string, { desc: string, count: integer, streak?: integer }>?
local counts

---@class LeaderSeq
---@field keys string raw bytes typed so far
---@field last number time of the last key (ms)
---@field slow boolean some gap so far exceeded the threshold
---@field maps table<string, string> lhsraw -> desc for Normal-mode mappings under <leader>
---@field match? { keys: string, slow: boolean } an exact match that also prefixes longer mappings
---@type LeaderSeq?
local seq

local function now_ms()
  return uv.hrtime() / 1e6
end

local function load()
  if counts then
    return counts
  end
  counts = {}
  local f = io.open(opts.file, "r")
  if f then
    local ok, data = pcall(vim.json.decode, f:read("*a"))
    f:close()
    if ok and type(data) == "table" then
      counts = data
    end
  end
  return counts
end

local function save()
  vim.fn.mkdir(vim.fs.dirname(opts.file), "p")
  local f, err = io.open(opts.file, "w")
  if not f then
    vim.notify("leader_cheatsheet: " .. err, vim.log.levels.WARN)
    return
  end
  f:write(vim.json.encode(counts))
  f:close()
end

--- Display form of raw keys, with the leader prefix spelled as <leader>.
local function label(raw)
  local leader = vim.g.mapleader or "\\"
  return "<leader>" .. vim.fn.keytrans(raw:sub(#leader + 1))
end

---@return table<string, string>
local function leader_maps(leader)
  local maps = {}
  local function add(list)
    for _, km in ipairs(list) do
      local raw = km.lhsraw
      if raw and vim.startswith(raw, leader) and not (km.desc or ""):find("which-key-trigger", 1, true) then
        maps[raw] = km.desc or km.rhs or ""
      end
    end
  end
  add(vim.api.nvim_get_keymap("n"))
  add(vim.api.nvim_buf_get_keymap(0, "n")) -- buffer-local wins
  return maps
end

--- Count a hesitant run, or advance the quick-run streak of a recorded mapping.
local function record(keys, desc, slow)
  local c = load()
  local name = label(keys)
  local entry = c[name]
  if slow then
    entry = entry or { desc = desc, count = 0 }
    entry.desc = desc ~= "" and desc or entry.desc
    entry.count = entry.count + 1
    entry.streak = 0
    c[name] = entry
  elseif entry then
    entry.streak = (entry.streak or 0) + 1
    if entry.streak >= opts.forget_after then
      c[name] = nil
    end
  else
    return -- quick run of a mapping that was never recorded
  end
  save()
end

--- Finish `keys` (which must be an exact mapping) and record how it was typed.
local function finish(keys, slow)
  record(keys, seq.maps[keys], slow)
  seq = nil
end

---@param typed string
local function on_key(_, typed)
  if typed == nil or typed == "" then
    return
  end
  local t = now_ms()

  if not seq then
    local leader = vim.g.mapleader or "\\"
    local mode = vim.api.nvim_get_mode()
    if typed == leader and mode.mode == "n" and not mode.blocking then
      seq = { keys = typed, last = t, slow = false, maps = leader_maps(leader) }
    end
    return
  end

  if typed == ESC then
    seq = nil
    return
  end

  local keys = seq.keys .. typed
  local slow = seq.slow or (t - seq.last) > opts.threshold_ms
  local exact, longer = seq.maps[keys] ~= nil, false
  for lhs in pairs(seq.maps) do
    if #lhs > #keys and vim.startswith(lhs, keys) then
      longer = true
      break
    end
  end

  if exact and not longer then
    return finish(keys, slow)
  elseif longer then
    seq.keys, seq.last, seq.slow = keys, t, slow
    seq.match = exact and { keys = keys, slow = slow } or nil
  elseif seq.match then
    -- The key broke a longer mapping, so the earlier exact match ran instead.
    return finish(seq.match.keys, seq.match.slow)
  else
    seq = nil
  end
end

local function observe_getcharstr()
  local getcharstr = vim.fn.getcharstr
  vim.fn.getcharstr = function(...)
    if select("#", ...) > 0 then
      return getcharstr(...) -- may only peek at the key or read it without waiting
    end
    local ok, char = pcall(getcharstr)
    if not ok then
      seq = nil -- interrupted with <C-c>
      error(char, 0)
    end
    on_key(nil, char)
    return char
  end
end

function M.show()
  local items = {}
  for keys, e in pairs(load()) do
    items[#items + 1] = { keys = keys, desc = e.desc, count = e.count }
  end
  if #items == 0 then
    vim.notify("No hesitant <leader> keymaps recorded yet", vim.log.levels.INFO)
    return
  end
  table.sort(items, function(a, b)
    if a.count ~= b.count then
      return a.count > b.count
    end
    return a.keys < b.keys
  end)

  local kw, dw = 0, 0
  for _, it in ipairs(items) do
    kw = math.max(kw, vim.fn.strdisplaywidth(it.keys))
    dw = math.max(dw, vim.fn.strdisplaywidth(it.desc))
  end
  local function pad(s, w)
    return s .. string.rep(" ", w - vim.fn.strdisplaywidth(s))
  end
  local lines = {}
  for _, it in ipairs(items) do
    lines[#lines + 1] = ("%s  %s  %d回"):format(pad(it.keys, kw), pad(it.desc, dw), it.count)
  end

  local width = 0
  for _, l in ipairs(lines) do
    width = math.max(width, vim.fn.strdisplaywidth(l))
  end
  local buf = vim.api.nvim_create_buf(false, true) -- unlisted scratch buffer, wiped on hide
  vim.api.nvim_buf_set_lines(buf, 0, -1, false, lines)
  vim.bo[buf].bufhidden = "wipe"
  vim.bo[buf].modifiable = false
  local height = math.min(#lines, math.max(1, vim.o.lines - 6))
  local win = vim.api.nvim_open_win(buf, true, {
    relative = "editor",
    width = math.min(width, vim.o.columns - 4),
    height = height,
    row = math.floor((vim.o.lines - height) / 2) - 1,
    col = math.floor((vim.o.columns - width) / 2),
    style = "minimal",
    border = "rounded",
    title = " LeaderCheatsheet ",
    title_pos = "center",
    footer = " q: close ",
    footer_pos = "right",
  })
  -- nowait: close at once even if some other mapping starts with q.
  vim.keymap.set("n", "q", function()
    vim.api.nvim_win_close(win, true)
  end, { buffer = buf, nowait = true, desc = "Close cheatsheet" })
end

---@param o? { threshold_ms?: integer, file?: string }
function M.setup(o)
  opts = vim.tbl_extend("force", opts, o or {})
  vim.on_key(on_key, vim.api.nvim_create_namespace("leader_cheatsheet"))
  if vim.fn.has("nvim-0.13") == 1 then
    observe_getcharstr()
  end
  vim.api.nvim_create_user_command("LeaderCheatsheet", M.show, {
    desc = "List <leader> keymaps typed with a hesitation, most frequent first",
  })
end

return M
