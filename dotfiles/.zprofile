# Platform-Specific Configuration
if [[ "$(uname)" == "Darwin" ]]; then
  # Avoid descriptor exhaustion when coding agents load skills and MCP servers.
  ulimit -Sn 4096
  eval "$(/opt/homebrew/bin/brew shellenv)"
  export JAVA_HOME=$(/usr/libexec/java_home)
  export HOMEBREW_CASK_OPTS="--no-quarantine"
  export PATH="/opt/homebrew/opt/openjdk/bin:$PATH"
fi

# Editor Configuration
if command -v nvim >/dev/null 2>&1; then
  export EDITOR="nvim"
elif command -v vim >/dev/null 2>&1; then
  export EDITOR="vim"
else
  export EDITOR="nano"
fi
export VISUAL="$EDITOR"

# Locale and Basic Environment
export LANG="${LANG:-en_US.UTF-8}"
export LANGUAGE="${LANGUAGE:-en}"
export LC_ALL="${LC_ALL:-en_US.UTF-8}"

# PATH Configuration
export BUN_INSTALL="$HOME/.bun"
export PATH="$BUN_INSTALL/bin:$PATH"
export PATH="$HOME/.local/bin:$PATH"
export PATH="$HOME/workspace/dotfiles/bin:$PATH"
export PATH="/usr/local/go/bin:$PATH"
export PATH="$HOME/go/bin:$PATH"
export PATH="$HOME/.local/share/nvim/mason/bin:$PATH"
[[ -d "$HOME/.opencode/bin" ]] && export PATH="$HOME/.opencode/bin:$PATH"
[[ -d "$HOME/.grok/bin" ]] && export PATH="$HOME/.grok/bin:$PATH"

export PNPM_HOME="$HOME/.local/share/pnpm"
# Appends both layouts safely; satisfies v11 on Ubuntu and v10 on macOS
case ":$PATH:" in
  *":$PNPM_HOME/bin:$PNPM_HOME:"*) ;;
  *) export PATH="$PNPM_HOME/bin:$PNPM_HOME:$PATH" ;;
esac

# Pager and Display Configuration
export PAGER="less"
export COLORTERM="truecolor"
export LESS="-g -i -M -R -S -w -z-4 -F -X"
export LESSUTFCHARDEF='23fb-23fe:w,2665-2665:w,2b58-2b58:w,e000-e00a:w,e0a0-e0a3:p,e0b0-e0bf:p,e0c0-e0c8:w,e0ca-e0ca:w,e0cc-e0d7:w,e200-e2a9:w,e300-e3e3:w,e5fa-e6b5:w,e700-e7c5:w,ea60-ec1e:w,ed00-efce:w,f000-f2ff:w,f300-f375:w,f400-f533:w,f0001-f1af0:w'
export LESSUTFBINFMT='*n%C'
export MANPAGER="sh -c 'col -bx | bat -l man -p'"

# Tool-Specific Configuration
export EZA_CONFIG_DIR="$HOME/.config/eza"
export BAT_STYLE="plain"
export KUBE_EDITOR='nvim'
export FUNCNEST=1000000
# Prevent OpenCode from double-loading ~/.claude/skills alongside ~/.agents/skills.
export OPENCODE_DISABLE_CLAUDE_CODE_SKILLS="${OPENCODE_DISABLE_CLAUDE_CODE_SKILLS:-1}"

# Docker BuildKit & CLI
export COMPOSE_DOCKER_CLI_BUILD=1
export DOCKER_BUILDKIT=1
export DOCKER_CLI_EXPERIMENTAL=enabled

# Python / VirtualEnv Safety
export PIP_REQUIRE_VIRTUALENV=true

# FZF Configuration
export FZF_DEFAULT_COMMAND='fd --type f --hidden --follow --exclude .git --exclude node_modules'
export FZF_ALT_C_COMMAND='fd --type d --hidden --follow --exclude .git --exclude node_modules'
export FZF_CTRL_T_COMMAND="$FZF_DEFAULT_COMMAND"
export FZF_DEFAULT_OPTS="${FZF_DEFAULT_OPTS:+$FZF_DEFAULT_OPTS }--ignore-case"
export FZF_DEFAULT_OPTS="${FZF_DEFAULT_OPTS:+$FZF_DEFAULT_OPTS }--style=full --color=dark"
export FZF_DEFAULT_OPTS="${FZF_DEFAULT_OPTS:+$FZF_DEFAULT_OPTS }--extended --algo=v2"

# Zsh Plugin Configuration
export ZSH_AUTOSUGGEST_STRATEGY=(history completion)
export ZSH_AUTOSUGGEST_USE_ASYNC=1

export HISTORY_SUBSTRING_SEARCH_FUZZY=1
export HISTORY_SUBSTRING_SEARCH_ENSURE_UNIQUE=1

# Expansion Configuration
export ZPWR_EXPAND_TO_HISTORY=true
export ZPWR_EXPAND=true
export ZPWR_EXPAND_SECOND_POSITION=true
typeset -ga ZPWR_EXPAND_BLACKLIST=(cd ls)
export ZPWR_EXPAND_PRE_EXEC_NATIVE=true
export ZPWR_EXPAND_ALL_POSITIONS=true
export ZPWR_EXPAND_BRACKETED_PASTE=true

# XDG Base Directory
export XDG_CACHE_HOME="${XDG_CACHE_HOME:-$HOME/.cache}"
# Sentinel to prevent duplicate sourcing in subshells
export ZPROFILE_READ=1
