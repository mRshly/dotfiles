local nix_provided_go_tools = {
  gofumpt = true,
  goimports = true,
  ["golangci-lint"] = true,
  delve = true,
  gomodifytags = true,
  impl = true,
}

return {
  {
    "neovim/nvim-lspconfig",
    opts = {
      servers = {
        gopls = { mason = false },
      },
    },
  },
  {
    "mason-org/mason.nvim",
    opts = function(_, opts)
      opts.ensure_installed = vim.tbl_filter(function(tool)
        return not nix_provided_go_tools[tool]
      end, opts.ensure_installed or {})
    end,
  },
  {
    "jay-babu/mason-nvim-dap.nvim",
    optional = true,
    opts = {
      automatic_installation = { exclude = { "delve" } },
    },
  },
}
