-- Record <leader> keymaps typed with a hesitation, then review them with :LeaderCheatsheet.
--
-- A key sequence that starts with <leader> in Normal mode counts once when it runs a
-- mapping and the gap between two adjacent keys exceeded `threshold_ms` at least once.
-- Sequences typed quickly, cancelled with <Esc>, or matching no mapping are not counted.
--
-- Keys are read with vim.on_key, so this works with which-key's getchar loop. which-key
-- replays the finished sequence with feedkeys("t"), which on_key also sees, but the replay
-- arrives with no gaps and so is never counted.
local M = {}

local uv = vim.uv
local ESC = vim.keycode("<Esc>")

local opts = {
  threshold_ms = 800,
  file = vim.fn.stdpath("state") .. "/leader-cheatsheet.json",
}

---@type table<string, { desc: string, count: integer }>?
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

local function record(keys, desc)
  local c = load()
  local name = label(keys)
  local entry = c[name] or { desc = desc, count = 0 }
  entry.desc = desc ~= "" and desc or entry.desc
  entry.count = entry.count + 1
  c[name] = entry
  save()
end

--- Finish `keys` (which must be an exact mapping) and count it when typed slowly.
local function finish(keys, slow)
  if slow then
    record(keys, seq.maps[keys])
  end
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

  vim.cmd("botright " .. math.min(#lines, 15) .. "new")
  local buf = vim.api.nvim_get_current_buf()
  vim.api.nvim_buf_set_lines(buf, 0, -1, false, lines)
  vim.bo[buf].buftype = "nofile"
  vim.bo[buf].bufhidden = "wipe"
  vim.bo[buf].swapfile = false
  vim.bo[buf].modifiable = false
  vim.api.nvim_buf_set_name(buf, "LeaderCheatsheet")
  vim.keymap.set("n", "q", "<cmd>close<cr>", { buffer = buf, desc = "Close cheatsheet" })
end

---@param o? { threshold_ms?: integer, file?: string }
function M.setup(o)
  opts = vim.tbl_extend("force", opts, o or {})
  vim.on_key(on_key, vim.api.nvim_create_namespace("leader_cheatsheet"))
  vim.api.nvim_create_user_command("LeaderCheatsheet", M.show, {
    desc = "List <leader> keymaps typed with a hesitation, most frequent first",
  })
end

return M
