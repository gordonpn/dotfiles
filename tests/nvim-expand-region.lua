local data = vim.fn.stdpath("data") .. "/lazy"
local lazy_path = data .. "/lazy.nvim"
local plugin_path = data .. "/vim-expand-region"
assert(vim.fn.isdirectory(lazy_path) == 1, "lazy.nvim checkout required: " .. lazy_path)
assert(vim.fn.isdirectory(plugin_path) == 1, "vim-expand-region checkout required: " .. plugin_path)

local sandbox = vim.fn.tempname()
local ok, err = xpcall(function()
  for _, kind in ipairs({ "DATA", "CONFIG", "STATE", "CACHE" }) do
    vim.env["XDG_" .. kind .. "_HOME"] = sandbox .. "/" .. kind:lower()
  end
  local lazy_home = vim.fn.stdpath("data") .. "/lazy"
  vim.fn.mkdir(lazy_home, "p")
  assert(vim.uv.fs_symlink(lazy_path, lazy_home .. "/lazy.nvim"))
  vim.opt.rtp:prepend(lazy_path)
  vim.o.loadplugins = true

  local lazy = require("lazy")
  local setup = lazy.setup
  -- Exercise the real lazy key handler without loading unrelated plugins.
  lazy.setup = function(specs)
    for _, spec in ipairs(specs) do
      if spec[1] == "terryma/vim-expand-region" then
        spec.dir = plugin_path
        setup({ spec }, { install = { missing = false }, change_detection = { enabled = false } })
        return
      end
    end
    error("expand-region plugin spec missing")
  end
  dofile("dotfiles/init.lua")
  vim.opt.clipboard = ""

  local function press(keys)
    vim.api.nvim_feedkeys(vim.keycode(keys), "xt", false)
  end

  local function reset()
    press("<Esc>")
    vim.api.nvim_buf_set_lines(0, 0, -1, false, { "alpha beta" })
    vim.api.nvim_win_set_cursor(0, { 1, 0 })
  end

  local function expect_selection(expected, mode)
    assert(vim.fn.mode() == mode, "expected mode " .. mode .. " for " .. expected .. "; got " .. vim.fn.mode())
    local region = vim.fn.getregion(vim.fn.getpos("v"), vim.fn.getpos("."), { type = mode })
    assert(vim.deep_equal(region, { expected }), "expected selection " .. expected .. ", got " .. vim.inspect(region))
  end

  local function expect_select_replacement(key)
    reset()
    press("v4l<C-g>")
    assert(vim.fn.mode() == "s", "expected Select mode")
    press(key .. "<Esc>")
    local actual = vim.api.nvim_get_current_line()
    assert(actual == key .. " beta", "Select " .. key .. " should replace alpha; got " .. actual)
  end

  for _, key in ipairs({ "+", "_" }) do
    expect_select_replacement(key)
  end

  reset()
  press("+")
  expect_selection("alpha", "v")
  press("+")
  expect_selection("alpha beta", "V")
  press("_")
  expect_selection("alpha", "v")

  for _, key in ipairs({ "+", "_" }) do
    expect_select_replacement(key)
  end

  -- A manual selection is not the start of an expand-region history.
  reset()
  press("v9l+")
  expect_selection("alpha", "v")

  press("<Esc>")
  for _, operator in ipairs({ "y", "d", "c" }) do
    vim.api.nvim_buf_set_lines(0, 0, -1, false, { "alpha beta", "gamma", "delta" })
    vim.api.nvim_win_set_cursor(0, { 1, 0 })
    vim.fn.setreg('"', "")
    press(operator .. "+<Esc>")
    assert(vim.fn.getreg('"') == "alpha beta\ngamma\n", operator .. "+ should use the native linewise motion")
  end
end, debug.traceback)

vim.fn.delete(sandbox, "rf")
assert(ok, err)
print("expand-region key behavior passed")
