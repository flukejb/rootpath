# Records each command so exercises can tell what was run, and tells the
# web page a command has finished (OSC 7777) so it can check your work.
case $- in *i*) ;; *) return ;; esac
HISTCONTROL=
HISTTIMEFORMAT=
__lab_last=
__lab_prompt() {
  local rc=$? line num cmd
  line=$(HISTTIMEFORMAT= builtin history 1)
  if [[ $line =~ ^\ *([0-9]+)\*?\ +(.*)$ ]]; then
    num=${BASH_REMATCH[1]}
    # Keep multi-line commands on one record.
    cmd=${BASH_REMATCH[2]}
    cmd=${cmd//$'\n'/ ; }
  else
    num=0 cmd=
  fi
  if [[ -n $__lab_last && $num != "$__lab_last" ]]; then
    printf '%s\t%s\t%s\t%s\n' "$rc" "$USER" "$PWD" "$cmd" >> /var/lib/lab/history 2>/dev/null
  fi
  __lab_last=$num
  printf '\033]7777;done\007'
  return $rc
}
PROMPT_COMMAND=__lab_prompt
PS1='\[\e[1;34m\]\u@lab\[\e[0m\]:\[\e[36m\]\w\[\e[0m\]\$ '
