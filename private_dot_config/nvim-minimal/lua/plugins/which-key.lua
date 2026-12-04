-- Key clues (Phase 1). Chosen after comparing a hand-written version and mini.clue:
-- all three work by mapping trigger keys with `nowait` and reading the next keys.
-- which-key's default `<auto>` puts a trigger on every prefix of existing mappings
-- (mini.clue instead makes you declare each trigger).
return {
  {
    "folke/which-key.nvim",
    event = "VeryLazy",
    opts = {
      -- "helix": a narrow vertical popup in the bottom-right corner (col/row = -1).
      -- Default "classic" spans the full width at the bottom; "modern" is centered.
      preset = "helix",
      -- Group labels for the leader prefixes defined in lua/config/keymaps.lua.
      spec = {
        { "<leader>b", group = "buffer" },
        { "<leader>c", group = "code" },
        { "<leader>f", group = "file" },
        { "<leader>q", group = "quit" },
        { "<leader>w", group = "windows" },
        { "<leader>x", group = "lists" },
      },
    },
    keys = {
      {
        "<leader>?",
        function()
          require("which-key").show({ global = false })
        end,
        desc = "Buffer-local keymaps",
      },
    },
  },
}
