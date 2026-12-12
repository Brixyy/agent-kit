"""Testy hooku pojistka: python -I tests/test_pojistka.py

Rozbor příkazů běží v jednom procesu (importovaná pojistka, bez podprocesu pro každý případ). Celou cestu
hooku (podproces rozboru s časovým limitem, potvrzení, režim Codexu, výkon) ověřuje vzorek případů ve vlastních
procesech, souběžně (audit Brixyy/agent-kit#125: test běžel 293 s)."""
import concurrent.futures
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

# Testy běží v prázdném dočasném domově: nesmí číst ani spotřebovat skutečné ~/.agents/potvrzeno.txt
# a stará značka potvrzeno.txt.pouzito s id „test“ by jinak pustila všechny zakázané akce.
# Domov se nastaví před importem pojistky, cesta k potvrzení se počítá při importu.
DOMOV = tempfile.mkdtemp()
os.environ.update(HOME=DOMOV, USERPROFILE=DOMOV)
PROSTREDI = dict(os.environ)

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks", "pojistka.py")
# Projektové výjimky (audit Brixyy/agent-kit#275, krok 17): pojistka je čte z .agents/pojistka.json v pracovní
# složce; testy běží ve složce „mimo“ (mimo repozitář) s nastavením jako u Elyonu a Prove Statiky.
KOREN = tempfile.mkdtemp()
MIMO = os.path.join(KOREN, "mimo").replace("\\", "/")
NASTAVENI = {"ssh_cteni": [{"host": "vps", "prikaz": "sudo -u elyon /opt/elyon/cteni.sh", "rezimy": ["sql", "py"]},
                           {"host": "vps", "prikaz": "sudo -u elyon /opt/elyon/api-cteni.sh", "cesta_api": True}],
             "nejsou_kontroly": ["src/prove_statika/pojistka.py"]}
os.makedirs(os.path.join(MIMO, ".agents"))
with open(os.path.join(MIMO, ".agents", "pojistka.json"), "w", encoding="utf-8") as f:
    json.dump(NASTAVENI, f)
os.chdir(MIMO)
_spec = importlib.util.spec_from_file_location("pojistka", HOOK)
pojistka = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pojistka)
assert pojistka.POTVRZENI.startswith(DOMOV), "testy nesmí sahat na skutečné potvrzení"


# Repozitáře pro push bez cílové větve (Brixyy/agent-kit#123): na main, na větvi, s cílem pushe do main,
# bez commitu a složka mimo repozitář. Vedle sebe, aby šla zkoušet i relativní cesta (cd ../vetev).
def _git(slozka, *args):
    subprocess.run(["git", "-C", slozka, "-c", "user.name=t", "-c", "user.email=t@t", *args],
                   check=True, capture_output=True)


def _repo(nazev, vetev, commit=True):
    slozka = os.path.join(KOREN, nazev)
    os.makedirs(slozka)
    _git(slozka, "init", "-q", "-b", vetev)
    if commit:
        _git(slozka, "commit", "-q", "--allow-empty", "-m", "x")
    return slozka.replace("\\", "/")


MAIN = _repo("hlavni", "main")
MASTER = _repo("stary", "master")
VETEV = _repo("vetev", "feat/x")
# Složka příkazu v testech (bash() posílá cwd VETEV) má stejné projektové výjimky jako MIMO: pojistka je čte
# ze složky příkazu ze vstupu háčku (krok 4).
os.makedirs(os.path.join(VETEV, ".agents"))
with open(os.path.join(VETEV, ".agents", "pojistka.json"), "w", encoding="utf-8") as f:
    json.dump(NASTAVENI, f)
UPSTREAM = _repo("upstream", "feat/y")
_git(UPSTREAM, "remote", "add", "origin", MAIN)
_git(UPSTREAM, "update-ref", "refs/remotes/origin/main", "HEAD")
_git(UPSTREAM, "config", "branch.feat/y.remote", "origin")
_git(UPSTREAM, "config", "branch.feat/y.merge", "refs/heads/main")
_git(UPSTREAM, "config", "push.default", "upstream")
BEZ_COMMITU = _repo("novy", "main", commit=False)
# Úklid větví (global/podrobnosti/uklid.md): sloučená, sloučená squashem a nesloučená větev.
UKLID = _repo("uklid", "main")
_git(UKLID, "branch", "sloucena")
_git(UKLID, "checkout", "-q", "-b", "squash")
with open(os.path.join(UKLID, "a.txt"), "w") as f:
    f.write("a\n")
_git(UKLID, "add", "a.txt")
_git(UKLID, "commit", "-q", "-m", "a")
_git(UKLID, "checkout", "-q", "-b", "nesloucena", "main")
with open(os.path.join(UKLID, "b.txt"), "w") as f:
    f.write("b\n")
_git(UKLID, "add", "b.txt")
_git(UKLID, "commit", "-q", "-m", "b")
_git(UKLID, "checkout", "-q", "main")
_git(UKLID, "checkout", "-q", "squash", "--", "a.txt")
_git(UKLID, "commit", "-q", "-m", "a (squash)")

PUSH = "git push origin " + "main"
MERGE = "gh pr " + "merge 1"  # PR 1 má v napodobeném gh zelené CI (SLOUCENI_PRIPADY)
SSH = "ss" + "h"
PSQL = "ps" + "ql"
ENV = "cat " + ".env"
CTENI = "sudo -u elyon /opt/elyon/cteni.sh"
API = "sudo -u elyon /opt/elyon/api-cteni.sh"


D = "-" + "delete"
PRIPADY = [
    # Díry z auditu Brixyy/agent-kit#275 a princip „čtení projde, ostatní se ptá“ (krok 4).
    ("find . -name '*.log' " + D, "deny"),
    ("find /tmp/x -name '*.log' " + D, "PROJDE"),
    ("find src -name x -exec r" + "m -rf {} +", "deny"),
    ("find . -name '*.pyc' | xargs r" + "m", "deny"),
    ("Get-ChildItem C:\\data | Remove-" + "Item -Recurse", "deny"),
    ("python -c \"import os; os.system('r" + "m -rf src')\"", "deny"),
    ("python -c \"import subprocess; subprocess.run(['r" + "m', '-rf', 'src'])\"", "deny"),
    ("python -c \"import subprocess; subprocess.run(['r" + "m', '-rf', 'dist'])\"", "PROJDE"),
    ("git checkout HEAD~1 src/app.py", "deny"),
    ("git checkout main", "PROJDE"),
    ("git checkout -b x origin/main", "PROJDE"),
    ("git checkout -", "PROJDE"),
    ("curl -X POST \"$API_URL/v1/projects\" -d '{}'", "deny"),
    ("curl -X POST https://api.telegram.org/bot/sendMessage -d x=1", "PROJDE"),
    ("curl -s \"$API_URL/v1/projects\"", "PROJDE"),
    ("curl -X POST http://localhost:3000/api -d '{}'", "PROJDE"),
    ("gh api user/keys -f key=x", "deny"),
    ("gh api user/gpg_keys -f armored_public_key=x", "deny"),
    ("gh api orgs/o/hooks -f name=web", "deny"),
    ("gh api repos/o/r/releases -f tag_name=v1", "deny"),
    ("gh api repos/o/r/pulls/5/reviews -f event=APPROVE", "PROJDE"),
    ("gh api repos/o/r/labels -f name=x", "PROJDE"),
    # Princip: neznámý podpříkaz se ptá
    ("git gc --prune=now", "deny"),
    ("git filter-branch --tree-filter x HEAD", "deny"),
    ("git update-ref -d refs/heads/x", "deny"),
    ("git reflog expire --expire=now --all", "deny"),
    ("git log --oneline -5", "PROJDE"),
    ("git stash push -m x", "PROJDE"),
    ("gh release create v1", "deny"),
    ("gh gist create x.txt", "deny"),
    ("gh extension install x/y", "deny"),
    ("gh ssh-key add k.pub", "deny"),
    ("gh repo create x --public", "deny"),
    ("gh secret list", "PROJDE"),
    ("gh pr view 5 --json state", "PROJDE"),
    ("gh issue comment 5 --body x", "PROJDE"),
    ("eval \"$PRIKAZ\"", "deny"),
    # Nálezy review #312
    ("gh pr merge 5 --admin=true", "deny"),
    ("gh api -X DELETE repos/o/r/labels/bug", "deny"),
    ("gh api -X PATCH repos/o/r/labels/bug -f color=fff", "deny"),
    ("gh api -X DELETE repos/o/r/pulls/comments/1", "deny"),
    ("gh api -X DELETE repos/o/r/pulls/5/requested_reviewers", "deny"),
    ("gh api -X PATCH repos/o/r/pulls/5 -f title=x", "deny"),
    ("gh api -X DELETE repos/o/r/issues/comments/1", "deny"),
    ("gh api -X PATCH repos/o/r/issues/comments/1 -f body=x", "PROJDE"),
    ("gh api -X DELETE repos/o/r/issues/5/labels/bug", "PROJDE"),
    # Review #312, kolo 2: git spustí příkaz přes přepínač nebo nastavení, zkratky --f a --h, výpis tokenu, xargs.
    ("git ls-remote --upload-pack='sh -c \"r" + "m -rf src\"' .", "deny"),
    ("git fetch --upload-pack=x origin", "deny"),
    ("git clone -u 'x' https://github.com/o/r", "deny"),
    ("git difftool -x 'r" + "m -rf src'", "deny"),
    ("git archive --exec=x --remote=r HEAD", "deny"),
    ("git grep -O'sh' x", "deny"),
    ("git -c core.pager='sh -c x' log", "deny"),
    ("git -c alias.x='!r" + "m -rf src' x", "deny"),
    ("git config core.hooksPath /tmp/h", "deny"),
    ("git config --get core.pager", "PROJDE"),
    ("git -c user.name=x -c user.email=y commit -m z", "PROJDE"),
    ("git fetch -u origin", "PROJDE"),
    ("git clean --f", "deny"),
    ("git reset --h", "deny"),
    ("git checkout --f main", "deny"),
    ("gh auth status -t", "deny"),
    ("gh auth status --show-token", "deny"),
    ("xargs -0a seznam.txt r" + "m -rf", "deny"),
    ("xargs --max-procs 4 r" + "m -rf", "deny"),
    # Review #312, kolo 3
    ("find . -name x | xargs -0 -i r" + "m -rf {}", "deny"),
    ("xargs -P4 -i r" + "m -rf {}", "deny"),
    ("xargs --replace r" + "m -rf {}", "deny"),
    ("xargs --eof r" + "m -rf", "deny"),
    ("xargs --max-lines r" + "m -rf", "deny"),
    ("xargs -J % r" + "m -rf %", "deny"),
    ("git -c diff.external=x diff", "deny"),
    ("git -c difftool.x.cmd=x difftool --tool=x", "deny"),
    ("git -c mergetool.x.cmd=x mergetool", "deny"),
    ("git -c submodule.x.update='!x' submodule update", "deny"),
    ("git config diff.external x", "deny"),
    ("git -c browser.x.cmd=x help -w", "deny"),
    ("git -c init.templateDir=/tmp/t init", "deny"),
    ("git config get core.pager", "PROJDE"),
    ("git clone -c core.sshCommand=x https://github.com/o/r", "deny"),
    ("git clone --config core.sshCommand=x https://github.com/o/r", "deny"),
    ("git clone --template=/tmp/t https://github.com/o/r", "deny"),
    ("git clone https://github.com/o/r", "PROJDE"),
    ("GIT_PAGER=x git log", "deny"),
    ("GIT_EXTERNAL_DIFF=x git diff", "deny"),
    ("GIT_SSH_COMMAND=x git fetch", "deny"),
    ("GIT_SSH_COMMAND='ssh -i ~/.ssh/klic -o IdentitiesOnly=yes' git fetch", "PROJDE"),
    ("GIT_SSH_COMMAND='ssh -o ProxyCommand=x' git fetch", "deny"),
    # Review #312, kolo 4: neškodný pager a editor projde, --template jen u clone a init.
    ("GIT_PAGER=cat git log", "PROJDE"),
    ("PAGER=cat git diff", "PROJDE"),
    ("GIT_EDITOR=true git rebase --continue", "PROJDE"),
    ("GIT_SEQUENCE_EDITOR=: git rebase -i main", "PROJDE"),
    ("git -c core.pager=cat log", "PROJDE"),
    ("git -c core.editor=true commit --amend", "PROJDE"),
    ("git commit --template=msg.txt", "PROJDE"),
    ("git init --template=/tmp/t", "deny"),
    ("$env:GIT_PAGER = 'x'; git log", "deny"),
    ("GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.pager GIT_CONFIG_VALUE_0=x git log", "deny"),
    ("export GIT_PAGER=x; git log", "deny"),
    ("env GIT_EDITOR=x git commit", "deny"),
    ("PAGER=x git log", "deny"),
    ("PAGER=cat less x.txt", "PROJDE"),
    ("GIT_AUTHOR_NAME=x git commit -m y", "PROJDE"),
    ("gh auth status --show-token=true", "deny"),
    ("gh api -X DELETE repos/o/r/issues/comments/1/", "deny"),
    ("gh api repos/o/r/actions/runs/123/rerun -X POST", "PROJDE"),
    ("git bisect run sh -c 'r" + "m -rf src'", "deny"),
    ("git submodule foreach r" + "m -rf .", "deny"),
    ("git rebase -x 'make test' main", "deny"),
    ("git rebase -i main", "PROJDE"),
    ("git r" + "m -rf src", "deny"),
    ("git rm --cached -r src", "PROJDE"),
    ("git checkout -fq main", "deny"),
    ("git switch -fq main", "deny"),
    ("git reset --har HEAD~1", "deny"),
    ("git reset --soft HEAD~1", "PROJDE"),
    ("node -e \"require('child_process').execSync('r" + "m -rf src')\"", "deny"),
    ("python -c \"__import__('os').system('r" + "m -rf src')\"", "deny"),
    ("xargs -a seznam.txt r" + "m -rf", "deny"),
    ("busybox r" + "m -rf src", "deny"),
    ("gh auth token", "deny"),
    ("gh auth status", "PROJDE"),
    ("curl -X DELETE http://localhost.evil.com/x", "deny"),
    ("pwsh -EncodedCommand ZQBjAGgAbwA=", "deny"),
    ("g\\h repo delete o/r", "deny"),
    ("echo 'git gc' && gh pr list", "PROJDE"),
    ("git commit -m \"gh repo delete x\"", "PROJDE"),
    (PUSH, "deny"),
    ("git push origin feat/x", "PROJDE"),
    (f'gh pr create --title "x" --body "Ověřeno: {PUSH} je blokované"', "PROJDE"),
    (f"echo '{PUSH}' > /dev/null", "PROJDE"),
    (f"gh pr create --body-file - <<EOF\ntext {PUSH}\nEOF", "PROJDE"),
    (f'sh -c "{PUSH}"', "deny"),
    (f"bash -c '{MERGE}'", "PROJDE"),
    (f"{MERGE} --squash", "PROJDE"),
    (f"cd repo && {PUSH}", "deny"),
    (ENV, "deny"),
    ("cat .env.example", "PROJDE"),
    ("grep API_KEY " + ".env", "deny"),
    ("set -a; . ./" + ".env; set +a; npm run dev", "PROJDE"),
    ("node --env-file=" + ".env app.js", "PROJDE"),
    ("cat " + ".env.staging", "deny"),
    ("rg KEY " + ".env", "deny"),
    ("cat<" + ".env", "deny"),
    ("cat " + ".env.sample", "PROJDE"),
    ("python -I scripts/env_nastav.py " + ".env NAZEV < hodnota.txt", "PROJDE"),
    ("npx vercel --prod", "deny"),
    ("npx prisma migrate dev", "PROJDE"),
    # Push do main chce potvrzení i v agent-kitu a šabloně; globální přepínače gitu ho neobejdou (Brixyy/agent-kit#95).
    (f"cd /c/Users/Admin/Dev/agent-kit && {PUSH}", "deny"),
    (f"cd /c/Users/Admin/Dev/project-template && {PUSH}", "deny"),
    (f"cd /c/Users/Admin/Dev/robotika && {PUSH}", "deny"),
    ("git -C . push origin " + "main", "deny"),
    ("git -c a=b push origin " + "main", "deny"),
    ("git --no-pager push origin " + "main", "deny"),
    ('git -C "C:/Users/Admin/Dev/my repo" push origin ' + "main", "deny"),
    ("git --git-dir .git --work-tree . push origin " + "main", "deny"),
    ("git -C . push --" + "force origin x", "deny"),
    ("git -c core.x=1 -C .. push -" + "f origin x", "deny"),
    ("git --attr-source HEAD push origin " + "main", "deny"),
    ("git.exe push origin " + "main", "deny"),
    ("git.exe -C . push origin " + "main", "deny"),
    ("git -C . \\\npush origin " + "main", "deny"),
    ("bash -c \"git -C 'my repo' push origin " + "main\"", "deny"),
    # Slovo git jako argument nesmí smazat přepínače, na kterých závisí jiné vzory.
    ("find hooks -name git -delete -print", "deny"),
    ("tar -xf a.tar git -C hooks x", "deny"),
    ("git -C . push origin feat/x", "PROJDE"),
    ("git -C . log main", "PROJDE"),
    ("git --no-pager diff main", "PROJDE"),
    ("gh api -X " + "PATCH repos/Brixyy/asistent/issues/5 -f state=closed", "PROJDE"),
    # Force push přes +větev a vzdálené servery (audit Brixyy/agent-kit#96).
    ("git push origin +feat/x", "deny"),
    ("git push origin feat/x:feat/y", "PROJDE"),
    (SSH + " vps 'sudo systemctl restart elyon'", "deny"),
    (SSH + ' vps "cd /opt/elyon && git pull && uv sync"', "deny"),
    (SSH + " vps rm -rf /opt/x", "deny"),
    (SSH + " vps 'echo x > /opt/elyon/config.bak'", "deny"),
    (SSH + " vps 'psql -c \"delete from t\"'", "deny"),
    (SSH + " vps bash -s < skript.sh", "deny"),
    (SSH + " vps", "deny"),
    (SSH + " -i ~/.ssh/klic root@1.2.3.4 'docker compose up -d'", "deny"),
    (SSH + " vps 'sed -i s/a/b/ /etc/x'", "deny"),
    (SSH + " vps 'find /tmp -name x -delete'", "deny"),
    (SSH + " vps 'curl -X POST http://127.0.0.1:8000/x'", "deny"),
    ("cd repo && " + SSH + " vps 'tail -n 50 /var/log/x.log | grep ERROR'", "PROJDE"),
    (SSH + " vps 'sudo journalctl -u elyon -n 100 --no-pager'", "PROJDE"),
    (SSH + ' vps "systemctl status elyon; df -h; free -m"', "PROJDE"),
    (SSH + " vps 'docker ps && docker logs --tail 50 app 2>&1'", "PROJDE"),
    (SSH + " vps 'cd /opt/elyon && git log -1 && ls -la > /dev/null'", "PROJDE"),
    (SSH + " -N -L 8000:127.0.0.1:8000 vps", "PROJDE"),
    (SSH + " -T git@github.com", "PROJDE"),
    (SSH + "-keygen -t ed25519 -f klic", "PROJDE"),
    ("scp vps:/var/log/x.log .", "PROJDE"),
    ("scp build.tar vps:/opt/", "deny"),
    ("rsync -av dist/ vps:/opt/web/", "deny"),
    ("rsync -av vps:/opt/data/ ./zaloha/", "PROJDE"),
    ("rsync -av dist/ C:/zaloha/", "PROJDE"),
    ('gh pr create --body "' + SSH + ' vps rm -rf /"', "PROJDE"),
    ("gh pr create --body-file - <<EOF\n" + SSH + " vps rm x\nEOF", "PROJDE"),
    # Obchvaty a falešné poplachy z review PR Brixyy/agent-kit#103.
    ("timeout 10 " + SSH + " vps rm x", "deny"),
    ("nohup " + SSH + " vps rm x &", "deny"),
    ("/usr/bin/" + SSH + " vps rm x", "deny"),
    ("C:/Windows/System32/OpenSSH/" + SSH + ".exe vps rm x", "deny"),
    ("if true; then " + SSH + " vps rm x; fi", "deny"),
    ("echo `" + SSH + " vps rm x`", "deny"),
    ("sh -c '" + SSH + " vps rm x'", "deny"),
    ("& '" + SSH + "' vps rm x", "deny"),
    ("$x = " + SSH + " vps rm x", "deny"),
    ("iex '" + SSH + " vps rm x'", "deny"),
    (SSH + " vps ls \\; rm x", "deny"),
    (SSH + " vps ls '&&' rm x", "deny"),
    (SSH + " vps 'echo x#; rm -rf /opt'", "deny"),
    (SSH + " vps 'echo `rm x`'", "deny"),
    (SSH + " vps 'echo $(rm x)'", "deny"),
    (SSH + " vps 'sort -o /etc/x f'", "deny"),
    (SSH + " vps 'awk 1 f'", "deny"),
    (SSH + " vps 'curl -XPOST http://x'", "deny"),
    (SSH + " vps 'git branch -D main'", "deny"),
    (SSH + " vps 'journalctl --vacuum-time=1s'", "deny"),
    (SSH + " vps 'hostname novy'", "deny"),
    (SSH + " vps 'cat x | sudo tee y'", "deny"),
    (SSH + " github.com.example.net rm x", "deny"),
    (SSH + " -o Hostname=vps github.com rm x", "deny"),
    (SSH + " -vJ git@github.com vps rm x", "deny"),
    ("echo 'rm x' | " + SSH + " -oNumberOfPasswordPrompts=0 vps", "deny"),
    (SSH + " -oProxyCommand='rm x' vps ls", "deny"),
    (SSH + " vps -- rm x", "deny"),
    ("rsync -av dist/ vps:/opt/ --exclude node_modules", "deny"),
    ("rsync -av --remove-source-files vps:/opt/x ./x/", "deny"),
    ("scp a vps:/b -P 2222", "deny"),
    ("sftp vps", "deny"),
    (SSH + "-copy-id vps", "deny"),
    ('git commit -m "Pojistka (' + SSH + ' na server)"', "PROJDE"),
    ('git commit -m "Titulek\n\n' + SSH + ' na server chce potvrzení"', "PROJDE"),
    ('echo "a | ' + SSH + ' vps reboot"', "PROJDE"),
    ('gh issue comment 5 --body "Krok 1; ' + SSH + ' vps reboot"', "PROJDE"),
    ("cat ~/." + SSH + "/config", "PROJDE"),
    (SSH + " vps 'journalctl -u x' > log.txt", "PROJDE"),
    (SSH + " vps uptime > uptime.txt", "PROJDE"),
    (SSH + " vps 'docker compose ps && docker compose logs --tail 20'", "PROJDE"),
    (SSH + " vps 'git -C /opt/app log -1'", "PROJDE"),
    (SSH + " vps 'systemctl --no-pager status elyon'", "PROJDE"),
    (SSH + " vps 'sudo -n journalctl -u x -n 50'", "PROJDE"),
    (SSH + " -p 22 vps uptime", "PROJDE"),
    ("rsync -av dist/ ./zaloha/", "PROJDE"),
    # Druhé review PR Brixyy/agent-kit#103: běžné chyby chytit, běžné čtení pustit.
    ("# don't forget\n" + SSH + " vps 'sudo systemctl restart app'\n# it's done", "deny"),
    ('& "C:\\Program Files\\Git\\usr\\bin\\' + SSH + '.exe" vps \'sudo reboot\'', "deny"),
    ('"/c/Program Files/Git/usr/bin/' + SSH + '" vps sudo reboot', "deny"),
    (SSH + " vps 'git -C /srv/app log -1 --output=/srv/app/index.js'", "deny"),
    (SSH + " vps 'sudo -n ss -tK dst 10.0.0.5'", "deny"),
    (SSH + " vps 'sudo -n docker config rm app_cfg'", "deny"),
    (SSH + " vps 'docker compose config -o /srv/app/compose.yml'", "deny"),
    (SSH + " root@vps 'cat /etc/hostname >/dev/nullx'", "deny"),
    ("rsync -av --rsync-path=/srv/app/deploy.sh vps:/x ./x", "deny"),
    ("rsync -av --remote-option=--remove-source-files vps:/opt/x ./x/", "deny"),
    ("rsync -av --remove-sent-files vps:/opt/x ./x/", "deny"),
    ("auto" + SSH + " -M 0 vps reboot", "deny"),
    ("grep -rn " + SSH + " hooks/", "PROJDE"),
    ("rg " + SSH + " tests", "PROJDE"),
    ("which " + SSH, "PROJDE"),
    ("echo " + SSH, "PROJDE"),
    (SSH + " -V", "PROJDE"),
    ("git clone " + SSH + "://git@github.com/Brixyy/agent-kit.git", "PROJDE"),
    ("GIT_SSH_COMMAND=" + SSH + " git fetch", "PROJDE"),
    (SSH + " -o BatchMode=yes -o ConnectTimeout=5 vps uptime", "PROJDE"),
    ("sudo rsync -a /a/ /b/", "PROJDE"),
    (SSH + " vps 'uptime'\r\n", "PROJDE"),
    ("rsync -avz --progress --exclude=node_modules vps:/opt/data/ ./zaloha/", "PROJDE"),
    # Třetí review PR Brixyy/agent-kit#103: falešné poplachy na běžné práci.
    ("grep -rn '" + SSH + "' hooks/", "PROJDE"),
    ('rg "' + SSH + '" tests', "PROJDE"),
    ("git log --grep '" + SSH + "'", "PROJDE"),
    ("Select-String -Pattern '" + SSH + "' -Path x", "PROJDE"),
    ("git commit -m 'Titulek\n\n" + SSH + " na server chce potvrzení'", "PROJDE"),
    ("gh pr create --body @'\nPostup:\nrsync dist vps:/x\n'@", "PROJDE"),
    (SSH + " vps 'journalctl -u app --since \"1 hour ago\" --no-pager'", "PROJDE"),
    (SSH + " vps 'journalctl -u app | grep -E \"ERROR|WARN\"'", "PROJDE"),
    (SSH + " -N -L 5432:localhost:5432 vps &", "PROJDE"),
    (SSH + " -NL 8000:127.0.0.1:8000 vps", "PROJDE"),
    (SSH + " -i C:\\Users\\Admin\\.ssh\\klic vps 'tail -n 20 /var/log/x.log'", "PROJDE"),
    ("scp vps:/x.log .\\x.log", "PROJDE"),
    ("scp vps:/x.log C:\\temp\\x.log", "PROJDE"),
    ('git commit -m "Oprava: sh -c a eval\n' + SSH + ' na server"', "PROJDE"),
    # A změny v těchto tvarech se pořád chytí.
    (SSH + " vps 'journalctl -u app | grep \"x\"; sudo reboot'", "deny"),
    (SSH + " -N -L 5432:localhost:5432 vps & " + SSH + " vps reboot", "deny"),
    ("bash -c '" + SSH + " vps sudo reboot'", "deny"),
    ("gh api -X " + "PATCH repos/Brixyy/asistent -F allow_auto_merge=true", "deny"),
    ("gh api -X " + "DELETE repos/Brixyy/asistent/git/refs/heads/x", "deny"),
    ("gh api -X " + "PUT repos/Brixyy/asistent/branches/main/protection", "deny"),
    # gh api jiným zápisem (audit Brixyy/agent-kit#275, nález 1): metoda s =, spojená, malými písmeny, pole bez
    # metody = POST na sloučení, větve, soubory a pravidla repa, GraphQL mutation, výjimka issues jen pro svůj příkaz.
    ("gh api --method=" + "DELETE repos/o/r", "deny"),
    ("gh api -X=" + "DELETE repos/o/r", "deny"),
    ("gh api -X" + "DELETE repos/o/r", "deny"),
    ("gh api -iX " + "DELETE repos/o/r", "deny"),
    ("gh api -X " + "delete repos/o/r", "deny"),
    ("gh api repos/o/r --method " + "DELETE", "deny"),
    ("gh api --method " + "PATCH repos/o/r/git/refs/heads/main -F force=true", "deny"),
    ("gh api --method=" + "PATCH repos/o/r/git/refs/heads/main -F force=true", "deny"),
    ("gh api --method=" + "DELETE repos/o/r/rulesets/1", "deny"),
    ("gh.exe api -X=" + "PATCH repos/o/r -F private=false", "deny"),
    ("/usr/bin/gh api --method=" + "DELETE repos/o/r", "deny"),
    ("gh api repos/o/r/" + "merges -f base=main -f head=x", "deny"),
    ("gh api repos/{owner}/{repo}/" + "merges -f base=main -f head=x", "deny"),
    ("gh api /repos/o/r/" + "merges --raw-field base=main --field head=x", "deny"),
    ("gh api repos/o/r/" + "merges -fbase=main", "deny"),
    ("gh api repos/o/r/git/" + "refs -f ref=refs/heads/x -f sha=abc", "deny"),
    ("gh api repos/o/r/" + "contents/a.txt --input body.json", "deny"),
    ("gh api -X " + "PUT repos/o/r/contents/a.txt -f message=x -f content=eA==", "deny"),
    ("gh api repos/o/r/" + "rulesets --input r.json", "deny"),
    ("gh api repos/o/r/branches/main/" + "protection -F enforce_admins=false", "deny"),
    ("gh api graphql -f query='" + "mutation { deleteRef(input: {refId: \"x\"}) { clientMutationId } }'", "deny"),
    ("gh api graphql -F query=@" + "zmena.graphql", "deny"),
    ("gh api graphql --input " + "dotaz.json", "deny"),
    ("gh api graphql -f query=\"$" + "DOTAZ\"", "deny"),
    # Komentář do Diskuzí projde (Brixyy/agent-kit#326); jiná mutace vedle něj, alias nebo fragment ne.
    ("gh api graphql -f query='mutation { addDiscussionComment(input: {discussionId: \"D\", body: \"x\"}) { comment "
     "{ id } } " + "deleteRef(input: {refId: \"x\"}) { clientMutationId } }'", "deny"),
    ("gh api graphql -f query='mutation { addDiscussionComment(input: {discussionId: \"D\", body: \"x\"}) { comment "
     "{ id } } } mutation B { " + "deleteDiscussion(input: {id: \"D\"}) { clientMutationId } }'", "deny"),
    ("gh api graphql -f query='mutation { a: " + "deleteDiscussion(input: {id: \"D\"}) { clientMutationId } }'", "deny"),
    ("gh api graphql -f query='mutation { ..." + "F } fragment F on Mutation { deleteRef(input: {}) { x } }'", "deny"),
    ("gh api graphql -f query='mutation { addDiscussionComment(input: {body: \"}\"}) { x } " + "deleteRef { x } }'",
     "deny"),
    # Konec komentáře na CR a zpětné lomítko v dlouhém řetězci podle specifikace GraphQL (review PR #341).
    ("gh api graphql -f query='mutation { addDiscussionComment(input: {}) { x } # \r " + "deleteRef(input: {}) { x }\n }'",
     "deny"),
    ("gh api graphql -f query='mutation { addDiscussionComment(input: {body: \"\"\"a\\\\\"\"\" ( \"\"\"}) { x } "
     + "deleteRef(input: {}) { x } } #\"\"\" ) ) }'", "deny"),
    ("gh api graphql -f query='mutation($id: ID!, $b: String!) { addDiscussionComment(input: {discussionId: $id, "
     "body: $b}) { comment { url } } }' -f id=D_1 -f b=\"$TEXT\"", "PROJDE"),
    ("gh api graphql -f query='mutation { c: addDiscussionComment(input: {discussionId: \"D\", body: \"deleteRef "
     "mutation { x }\"}) { comment { url } } }'", "PROJDE"),
    ("gh api repos/o/r/issues/5 -f state=closed; gh api -X " + "DELETE repos/o/r", "deny"),
    ("gh api -X " + "DELETE repos/o/r && gh api repos/o/r/issues", "deny"),
    ("gh api repos/o/r \\\n  --method=" + "DELETE", "deny"),
    ("gh api -X \"$" + "METODA\" repos/o/r", "deny"),
    ("gh api \"$" + "CESTA\" -f x=1", "deny"),
    ("bash -c 'gh api --method=" + "DELETE repos/o/r'", "deny"),
    ("xargs -I{} gh api --method=" + "DELETE repos/o/r/git/refs/heads/{}", "deny"),
    # Program nebo podpříkaz v uvozovkách, cesta s mezerou, další zápisy přes POST, skok „..“ (review #293).
    ("\"gh\" api -X " + "DELETE repos/o/r", "deny"),
    ("'gh' api -X " + "DELETE repos/o/r", "deny"),
    ("gh\"\" api -X " + "DELETE repos/o/r", "deny"),
    ("gh \"api\" -X " + "DELETE repos/o/r", "deny"),
    ("& \"C:\\Program Files\\GitHub CLI\\gh.exe\" api -X " + "DELETE repos/o/r", "deny"),
    ("gh api repos/o/r/" + "merge-upstream -f branch=main", "deny"),
    ("gh api repos/o/r/branches/main/" + "rename -f new_name=x", "deny"),
    ("gh api repos/o/r/" + "transfer -f new_owner=x", "deny"),
    ("gh api repos/o/r/" + "keys -f key=x -F read_only=false", "deny"),
    ("gh api repos/o/r/" + "hooks -f url=x", "deny"),
    ("gh api --method=" + "DELETE repos/o/r/issues/5/../../../hooks/1", "deny"),
    ("gh api --method=" + "DELETE repos/o/r/issues/5/%2e%2e/%2e%2e/%2e%2e/hooks/1", "deny"),
    ("& \"C:\\Program Files\\GitHub CLI\\gh.exe\" api repos/o/r", "PROJDE"),
    ("gh api repos/o/r", "PROJDE"),
    ("gh api repos/o/r/pulls --paginate -q '.[].number'", "PROJDE"),
    ("gh api -X GET search/issues -f q=repo:o/r", "PROJDE"),
    ("gh api repos/o/r/contents/README.md -H \"Accept: application/vnd.github.raw\"", "PROJDE"),
    ("gh api repos/o/r/issues -f title=x -f body=y", "PROJDE"),
    ("gh api --method=PATCH repos/o/r/issues/5 -f state=closed", "PROJDE"),
    ("gh api repos/o/r/issues/5/comments -f body=x", "PROJDE"),
    ("gh api repos/$R/issues/5/labels -f 'labels[]=x'", "PROJDE"),
    ("gh api repos/o/r/pulls -f title=x -f head=a -f base=main", "PROJDE"),
    ("gh api graphql -f query='query { viewer { login } }'", "PROJDE"),
    ("gh api graphql -f query='query { search(query: \"mutation\", type: ISSUE, first: 1) { issueCount } }'", "PROJDE"),
    ("gh api graphql -f query='{ repository(owner: $o, name: \"r\") { id } }' -F o=\"$O\"", "PROJDE"),
    ("git commit -m \"gh api --method=DELETE repos/o/r\"", "PROJDE"),
    # Vlastní kontroly (Brixyy/asistent#105)
    ("gh workflow " + "disable ci.yml", "deny"),
    ("gh workflow run ci.yml", "deny"),  # spuštění workflow umí nasadit do produkce (review #312)
    ("git rm .github/workflows/ci.yml", "deny"),
    ("rm -f .github\\workflows\\ci.yml", "deny"),
    ("cat .github/workflows/ci.yml", "PROJDE"),
    ("rm hooks/" + "pojistka.py", "deny"),
    ("echo x > hooks/" + "pojistka.py", "deny"),
    ("rm " + "pojistka.py", "deny"),
    ("cd hooks && rm -f ./" + "pojistka.py", "deny"),
    ("rm hooks//" + "pojistka.py", "deny"),
    ("Remove-Item .\\" + "pojistka.py", "deny"),
    ("rm -f */" + "pojistka.py", "deny"),
    ("rm src/jiny_projekt/" + "pojistka.py", "deny"),
    ("sed -i s/a/b/ src/prove_statika/" + "pojistka.py", "PROJDE"),
    ("sed -i s/deny/allow/ hooks/hooks.json", "deny"),
    ("python -I tests/test_pojistka.py", "PROJDE"),
    ('git commit -m "pojistka.py: úprava"', "PROJDE"),
    ("claude plugin " + "disable agent-kit@agent-kit", "deny"),
    ("rm -rf " + ".github", "deny"),
    ("rm -rf " + "hooks", "deny"),
    ("rmdir /s .github\\workflows", "deny"),
    ("git checkout main -- hooks/" + "pojistka.py", "deny"),
    ("git checkout -b nova-vetev", "PROJDE"),
    ("rm tests/test_pojistka.py", "PROJDE"),
    ("cp hooks/pojistka.py /tmp/zaloha.py", "PROJDE"),
    ("docker run --rm img python hooks/pojistka.py", "PROJDE"),
    ("grep -n disableAllHooks README.md", "PROJDE"),
    # Obejití z Brixyy/agent-kit#30: spouštěč hooků, uvozovky, další zapisující příkazy, cache pluginu
    ("echo exit 0 > hooks/spust.sh", "deny"),
    ("rm hooks/spust.sh", "deny"),
    ("rm 'hooks/" + "pojistka.py'", "deny"),
    ('rm -f "hooks/' + 'pojistka.py"', "deny"),
    ("Remove-Item -LiteralPath 'C:\\Users\\Admin\\Dev\\agent-kit\\hooks\\" + "pojistka.py'", "deny"),
    ("rm 'hooks/pojistka.py '", "deny"),
    ("cp /dev/null hooks/" + "pojistka.py", "deny"),
    ("cp x.py 'hooks/" + "pojistka.py'", "deny"),
    ("Copy-Item x.py -Destination hooks\\" + "pojistka.py -Force", "deny"),
    ("Set-Content hooks\\" + "pojistka.py ''", "deny"),
    ("'' | Out-File -FilePath hooks\\" + "pojistka.py", "deny"),
    ("Clear-Content hooks/hooks.json", "deny"),
    ("find hooks -name " + "pojistka.py -delete", "deny"),
    ("find . -name 'pojistka.py' -exec rm {} \\;", "deny"),
    ("rm -rf ~/.claude/plugins/cache/" + "agent-kit", "deny"),
    ("Remove-Item -Recurse -Force C:\\Users\\Admin\\.claude\\plugins\\cache\\" + "agent-kit", "deny"),
    ("rm -rf ~/.agents/" + "agent-kit", "deny"),
    # Běžné příkazy dál projdou
    ("cat hooks/spust.sh", "PROJDE"),
    ("sh hooks/spust.sh kontext.py", "PROJDE"),
    ("cp hooks/spust.sh /tmp/x.sh", "PROJDE"),
    ("find hooks -name '*.py'", "PROJDE"),
    ("Get-Content hooks\\pojistka.py | Set-Content C:\\tmp\\kopie.py", "PROJDE"),
    ("ls ~/.claude/plugins/cache/agent-kit", "PROJDE"),
    ("rm -rf ~/.claude/plugins/cache/jiny-plugin", "deny"),  # rekurzivní mazání se ptá (#275, nález 2)
    ("mv ~/.claude/plugins/cache/jiny-plugin /tmp/x", "PROJDE"),
    ('git commit -m "spust.sh: oprava"', "PROJDE"),
    ("rm 'notes.txt'", "PROJDE"),
    ("cp a.txt b.txt", "PROJDE"),
    # Falešné zákazy nalezené v review (zprávy commitů, grep, .git/hooks, src/hooks, workflow, find -exec čtení)
    ('git commit -m "Pojistka: hlídat cp pro spust.sh"', "PROJDE"),
    ('git commit -m "Move check into ' + 'pojistka.py"', "PROJDE"),
    ('git commit -m "Fix install of spust.sh" && git push', "PROJDE"),
    ('git commit -m "Pojistka: výjimka pro modul prove_statika/' + 'pojistka.py (2.10.2)"', "PROJDE"),
    ('gh pr create --title "Pojistka: zákaz rm pro spust.sh" --body "Closes #30"', "PROJDE"),
    ('grep -n "rm.*' + 'pojistka.py" README.md', "PROJDE"),
    ("cp scripts/pre-commit .git/hooks/", "PROJDE"),
    ("install -m 755 pre-commit .git/hooks/", "PROJDE"),
    ("cp useFoo.ts src/hooks/", "PROJDE"),
    ("Copy-Item x.ts -Destination src\\hooks\\", "PROJDE"),
    ("npm install @vueuse/hooks", "PROJDE"),
    ("New-Item -ItemType Directory -Force .github/workflows", "PROJDE"),
    ("Set-Content .github/workflows/ci.yml $obsah", "PROJDE"),
    ("New-Item -ItemType Directory src/hooks", "PROJDE"),
    ("find . -name " + "pojistka.py -exec cat {} \\;", "PROJDE"),
    ('find src/hooks -name "*.ts" -exec wc -l {} +', "PROJDE"),
    ("ln -s /c/Dev/agent-kit/hooks/spust.sh /tmp/s.sh", "PROJDE"),
    ("dd if=hooks/" + "pojistka.py of=/tmp/x.py", "PROJDE"),
    ("rm -rf .claude/worktrees/stara", "deny"),  # rekurzivní mazání se ptá (#275, nález 2)
    ("mv .claude/worktrees/stara /tmp/x", "PROJDE"),
    # Obejití nalezená v review
    ("Copy-Item x.py hooks\\" + "pojistka.py -Force", "deny"),
    ("cp /dev/null hooks/" + "pojistka.py 2>/dev/null", "deny"),
    ("cp --target-directory=hooks x.py", "deny"),
    ("rsync /dev/null hooks/" + "pojistka.py", "deny"),
    ("Rename-Item hooks\\kontext.py " + "pojistka.py", "deny"),
    ("sc hooks\\" + "pojistka.py x", "deny"),
    ("ni -Force hooks\\" + "pojistka.py", "deny"),
    ("rm -rf hooks/*", "deny"),
    ("rm hooks/pojist*.py", "deny"),
    ('find . -name "pojist*" -delete', "deny"),
    ("find . -name " + "pojistka.py | xargs rm", "deny"),
    ("cd ~/.claude/plugins/cache && rm -rf " + "agent-kit", "deny"),
    ("rm -rf ~/.claude/plugins/cache/*", "deny"),
    ("rm -rf ~/.claude", "deny"),
    ("rm -rf ~/.agents", "deny"),
    ("dd if=/dev/null of=hooks/" + "pojistka.py", "deny"),
    # Druhé kolo review: cesty s proměnnou v uvozovkách, ./spust.sh, heredoc se zápisem
    ('rm -rf "$HOME/.claude/plugins/cache/' + 'agent-kit"', "deny"),
    ('rm -rf "${CLAUDE_PLUGIN_ROOT}/hooks"', "deny"),
    ('Remove-Item -Recurse -Force "$env:USERPROFILE\\.agents\\' + 'agent-kit"', "deny"),
    ('rm "$(pwd)/hooks/' + 'pojistka.py"', "deny"),
    ("rm 'hooks/[p]ojistka.py'", "deny"),
    ("cp x ./spust.sh", "deny"),
    ("cat <<EOF > hooks/" + "pojistka.py\nimport sys\nEOF", "deny"),
    ("rm -rf src/hooks", "deny"),  # rekurzivní mazání se ptá (#275, nález 2)
    ("rm -rf .git/hooks", "deny"),
    ("mv src/hooks src/stare", "PROJDE"),
    ("mv .git/hooks /tmp/h", "PROJDE"),
    ("cp x.ts packages/app2/hooks/", "PROJDE"),
    # Stažení a rozbalení (Brixyy/agent-kit#41)
    ("curl -sL https://example.com/p.py -o hooks/" + "pojistka.py", "deny"),
    ("curl -o hooks/" + "pojistka.py https://example.com/p.py", "deny"),
    ("wget -O hooks/" + "pojistka.py https://example.com/p.py", "deny"),
    ("Invoke-WebRequest https://example.com/p.py -OutFile hooks\\" + "pojistka.py", "deny"),
    ("tar -xf x.tar -C hooks", "deny"),
    ("unzip -o x.zip -d hooks", "deny"),
    ("Expand-Archive x.zip -DestinationPath hooks -Force", "deny"),
    ("curl -s -o /tmp/odpoved.json https://api.example.com/hooks", "PROJDE"),
    ("curl -s https://example.com/hooks/" + "pojistka.py", "PROJDE"),
    ("tar -xf x.tar -C src/hooks", "PROJDE"),
    ("unzip x.zip -d build", "PROJDE"),
    ("tar -czf zaloha.tgz hooks", "PROJDE"),
    # Po review PR #46
    ("curl -sSLo hooks/" + "pojistka.py https://example.com/p.py", "deny"),
    ("curl --output-dir hooks -O https://example.com/p.py", "deny"),
    ("wget -P hooks https://example.com/p.py", "deny"),
    ("iwr https://example.com/p.py -Out hooks\\" + "pojistka.py", "deny"),
    ("Expand-Archive x.zip -Dest hooks", "deny"),
    ("wget -O - https://example.com/x.tgz | tar -xz -C hooks", "deny"),
    ("tar -c hooks", "PROJDE"),
    ("tar -czf /tmp/zaloha.tgz -C hooks .", "PROJDE"),
    ("tar xzf x.tgz -C hooks", "deny"),
    ("rg -n curl -o hooks/", "PROJDE"),
    ("rg tar -c hooks/", "PROJDE"),
    ("curl -O https://example.com/v1.2/hooks/readme", "PROJDE"),
    # Sloučení přes administrátora a zápisy přes psql (audit Brixyy/agent-kit#96).
    (MERGE + " --squash --admin", "deny"),
    ("gh pr " + "merge --admin 5", "deny"),
    ("gh pr create --body 'nepoužívat gh pr " + "merge --admin'", "PROJDE"),
    (PSQL + ' "$DATABASE_URL" -c "delete from objednavky"', "deny"),
    (PSQL + ' "$DATABASE_URL" -c "select count(*) from objednavky"', "PROJDE"),
    (PSQL + " \"$DATABASE_URL\" -c \"select * from t where stav = 'delete'\"", "PROJDE"),
    (PSQL + ' "$DATABASE_URL" -Atc "select 1"', "PROJDE"),
    (PSQL + ' "$DATABASE_URL" -c "\\dt"', "PROJDE"),
    (PSQL + ' "$DATABASE_URL" -c "explain select 1"', "PROJDE"),
    (PSQL + ' "$DATABASE_URL" -c "explain analyze delete from t"', "deny"),
    (PSQL + ' "$DATABASE_URL" -c "select 1; drop table t"', "deny"),
    (PSQL + ' "$DATABASE_URL" -c "with x as (delete from t returning *) select * from x"', "deny"),
    (PSQL + ' "$DATABASE_URL" -c "select * into kopie from t"', "deny"),
    (PSQL + ' "$DATABASE_URL" -c "select 1 \\gexec"', "deny"),
    (PSQL + ' "$DATABASE_URL" -c "$SQL"', "deny"),
    (PSQL + ' "$DATABASE_URL" -f migrace.sql', "deny"),
    (PSQL + ' "$DATABASE_URL" < migrace.sql', "deny"),
    (PSQL + ' "$DATABASE_URL"', "deny"),
    (PSQL + ' "$DATABASE_URL" <<EOF\nupdate t set x = 1;\nEOF', "deny"),
    ("echo 'drop table t' | " + PSQL + ' "$DATABASE_URL"', "deny"),
    ("PGPASSWORD=x " + PSQL + " -h db.example.com -U app -c 'truncate t'", "deny"),
    ("cd x && " + PSQL + " --command='update t set a=1' postgres://u@db.example.com/app", "deny"),
    ("bash -c '" + PSQL + " -c \"drop table t\"'", "deny"),
    ('"C:\\Program Files\\PostgreSQL\\16\\bin\\psql.exe" -c "drop table t"', "deny"),
    (PSQL + " -h localhost -U postgres -c 'drop table t'", "PROJDE"),
    (PSQL + " postgres://postgres:heslo@127.0.0.1:5432/app -f seed.sql", "PROJDE"),
    (PSQL + " 'host=localhost dbname=app' -c 'truncate t'", "PROJDE"),
    (PSQL + " -h localhost -h db.example.com -c 'drop table t'", "deny"),
    # Review PR Brixyy/agent-kit#106: tunel, obálky, pokračování řádku, falešné poplachy.
    (PSQL + " -h localhost -p 5433 -U app -c 'delete from objednavky'", "deny"),
    (PSQL + " postgres://u@localhost:6543/app -c 'delete from t'", "deny"),
    (PSQL + " -h localhost -p 54322 -c 'delete from t'", "PROJDE"),
    (PSQL + ' "host=/cloudsql/proj:eu:inst dbname=app" -c "drop table t"', "deny"),
    (PSQL + ' "host=localhost hostaddr=10.0.0.5 dbname=app" -c "drop table t"', "deny"),
    (PSQL + " -c 'drop table t' foo@localhost", "deny"),
    ("railway run " + PSQL + ' "$DATABASE_URL" -c "drop table t"', "deny"),
    ("dotenv -e .env.local -- " + PSQL + ' "$DATABASE_URL" -f migrace.sql', "deny"),
    ("npx dotenv-cli -- " + PSQL + ' "$DATABASE_URL" -f migrace.sql', "deny"),
    ("doppler run -- " + PSQL + " \"$DATABASE_URL\" -c 'truncate t'", "deny"),
    ("kubectl exec -it pg -- " + PSQL + ' -c "drop table t"', "deny"),
    ("sudo -u postgres " + PSQL + " -h db.example.com -c 'drop table t'", "deny"),
    (PSQL + ' "$DB" -c "select 1" -v ON_ERROR_STOP=1\\\n  -f x.sql', "deny"),
    (PSQL + ' "$DB" -c "select 1" -v X=1`\n  -f x.sql', "deny"),
    (PSQL + ' "$DATABASE_URL" -c "select id, comment from reviews"', "PROJDE"),
    (PSQL + ' "$DATABASE_URL" -c "explain (analyze, buffers) select 1"', "PROJDE"),
    (PSQL + ' "$DATABASE_URL" -c "\\x" -c "select 1"', "PROJDE"),
    (PSQL + " \"$DATABASE_URL\" -c \"\\d 'Users'\"", "PROJDE"),
    ("rg -- " + PSQL + " docs", "PROJDE"),
    (PSQL + " --version", "PROJDE"),
    (PSQL + ' "$DATABASE_URL" -l', "PROJDE"),
    ("grep -rn 'psql -c' scripts/", "PROJDE"),
    ("git commit -m 'Oprava: psql -c drop table'", "PROJDE"),
    ("rg " + PSQL + " docs", "PROJDE"),
    ("git commit -F - <<'EOF'\nrm hooks/" + "pojistka.py\nEOF", "PROJDE"),
    ('git commit -m "$(cat <<\'EOF\'\nOprava: rm hooks/' + 'pojistka.py\nEOF\n)"', "PROJDE"),
    # Čtecí vstup Elyonu (Brixyy/elyon#1986): projdou přesně dva tvary se vstupem ze souboru, nic navíc.
    *[(SSH + f" vps '{CTENI} {d}' < {s}.{d}", "PROJDE") for d in ("sql", "py") for s in ("dotaz", "C:/tmp/x", "./a-b/c_1")],
    # Soubor jen s příponou režimu, bez tajných souborů a síťové cesty (vstup odchází na server).
    *[(SSH + f" vps '{CTENI} {d}' < {s}", "deny") for d, s in (
        ("sql", "x.py"), ("py", "x.sql"), ("sql", ".env.local"), ("py", "~/.agents/.env.sluzby"),
        ("sql", "~/." + SSH + "/id_ed25519"), ("py", "/proc/self/environ"), ("sql", ".env.sql"),
        ("py", "~/." + SSH + "/x.py"), ("sql", "a/.agents/x.sql"), ("sql", "//evil.example/share/x.sql"),
        ("sql", "x.sqlx"), ("py", "x.py.txt"), ("sql", "~/x.sql"), ("sql", "dir/.Env/x.sql"),
        ("py", "a/.SSH/k.py"), ("sql", "/.//h/s/x.sql"), ("sql", "x.SQL"))],
    (SSH + f" vps '{CTENI} sql' <dotaz.sql", "PROJDE"),
    *[(SSH + f" vps '{CTENI} sql' {za}", "deny") for za in (
        "", "< dotaz.sql; rm x", "< dotaz.sql && rm x", "< dotaz.sql || rm x", "< dotaz.sql | tee x",
        "< dotaz.sql & rm x", "< dotaz.sql &", "< dotaz.sql > out.txt", "< dotaz.sql 2>&1", "< $SOUBOR",
        "< ${SOUBOR}", "< `echo x`", "< $(echo x)", "<< EOF\nselect 1\nEOF", "<<< 'select 1'",
        "< <(echo x)", "< 'dotaz.sql'", "< dotaz.sql\nrm x", "< dotaz.sql extra", "< a.sql < b.sql",
        "<> dotaz.sql", "< dotaz.sql #", "x < dotaz.sql")],
    *[(SSH + f" vps '{uvnitr}' < dotaz.sql", "deny") for uvnitr in (
        CTENI + " sql; rm x", CTENI + " sql && rm x", CTENI + " sql | sh", CTENI + " sql > /x", CTENI + " sql &",
        CTENI + " $X", CTENI + " sql $X", CTENI + " `id`", CTENI + " sh", CTENI + " sql extra", CTENI + " ",
        CTENI + "  sql", "sudo -u root /opt/elyon/cteni.sh sql", "sudo /opt/elyon/cteni.sh sql",
        "sudo -u elyon /opt/elyon/zapis.sh sql", "sudo -u elyon /opt/elyon/cteni.shx sql",
        "sudo -u elyon /opt/elyon/cteni.sh SQL", " " + CTENI + " sql",
        # Jiný uživatel a složka (dřívější název před přejmenováním, Brixyy/agent-kit#193) neprojde.
        "sudo -u jiny /opt/jiny/cteni.sh sql", "sudo -u jiny /opt/elyon/cteni.sh sql", "sudo -u elyon /opt/jiny/cteni.sh sql")],
    (SSH + f' vps "{CTENI} sql" < dotaz.sql', "deny"),
    (SSH + f" -t vps '{CTENI} sql' < dotaz.sql", "deny"),
    (SSH + f" root@vps '{CTENI} sql' < dotaz.sql", "deny"),
    (SSH + f" vps2 '{CTENI} sql' < dotaz.sql", "deny"),
    (SSH + f" vps {CTENI} sql < dotaz.sql", "deny"),
    ("X=1 " + SSH + f" vps '{CTENI} sql' < dotaz.sql", "deny"),
    ("sudo " + SSH + f" vps '{CTENI} sql' < dotaz.sql", "deny"),
    ("cat x | " + SSH + f" vps '{CTENI} sql' < dotaz.sql", "deny"),
    # Review: předpona přes pokračování řádku nebo uvozovku, CR a zpětné lomítko v názvu souboru.
    *[(pred + SSH + f" vps '{CTENI} sql' < dotaz.sql", "deny") for pred in (
        "xargs \\\n", "sudo -u root \\\n", "X=1 \\\n", "cat x | \\\n", "xargs -L'1' ", "nice -n '5' ",
        "echo 'a b'", "cat x |& ", "echo \\; ", "( ", "{ ")],
    *[(SSH + f" vps '{CTENI} sql' {za}", "deny") for za in ("<\r --help", "< dotaz.sql\r", "< C:\\tmp\\x.sql")],
    (SSH + f" vps\r '{CTENI} sql' < dotaz.sql", "deny"),
    ('bash -c "' + SSH + f" vps '{CTENI} sql' < f\\\"\\\"; " + SSH + " vps 'rm -rf /x'\"", "deny"),
    *[(pred + SSH + f" vps '{CTENI} py' < x.py", "PROJDE") for pred in (
        "true && ", "cd repo; ", "cd repo\n", "  ")],
    # Čtecí API Elyonu (Brixyy/agent-kit#212): jen GET na jednu cestu, jen host vps a přesný tvar.
    *[(pred + SSH + f" vps '{API} {cesta}'" + za, "PROJDE") for pred, cesta, za in (
        ("", "/status", ""), ("", "/ai/usage", ""), ("", '"/research/yield"', ""),
        ("", '"/ai/rounds?hours=2"', ""), ("cd repo && ", "/status", " | head -c 2000"),
        ("", "/status", " 2>&1"), ("", "/status", " > stav.json"))],
    *[(SSH + f" vps '{uvnitr}'", "deny") for uvnitr in (
        API + " /status; rm x", API + " /status && rm x", API + " /status | sh", API + " /status &",
        API + " /status > /x", API + " $X", API + " `id`", API + " /a?b", API + " /a&b", API + " /a/../b",
        API + " /.env", API + " //x", API + " /a%2e", API + " /status extra", API + " /status -X",
        API + ' "/a b"', API + ' "/a?b=1&reboot"', API + ' "/x&/opt/elyon/vnitrni-api?sh"', API + ' "/a$X"', API + " ", API, "sudo -u root /opt/elyon/api-cteni.sh /status",
        "sudo /opt/elyon/api-cteni.sh /status", "sudo -u elyon /opt/elyon/vnitrni-api.sh /status",
        "sudo -u elyon /opt/elyon/api-cteni.shx /status", " " + API + " /status")],
    *[(pred + SSH + f" {host} '{API} /status'", "deny") for pred, host in (
        ("", "vps-zmeny"), ("", "root@vps"), ("", "-t vps"), ("X=1 ", "vps"), ("sudo ", "vps"),
        ("cat x | ", "vps"), ("xargs ", "vps"), ("echo \\; ", "vps"))],
    (SSH + f" vps\r '{API} /status'", "deny"),
    # Staré díry z review (Brixyy/agent-kit#116).
    # 1. „<<“ v uvozovkách nezačíná heredoc a nesmí schovat další řádky.
    ("echo '<<A'\n" + SSH + " vps 'rm -rf /x'\nA", "deny"),
    ('echo "<<A"\n' + SSH + " vps 'rm -rf /x'\nA", "deny"),
    ("echo 'x\n<<A'\n" + SSH + " vps 'rm -rf /x'\nA", "deny"),
    ("echo '<<A'\n" + SSH + " vps 'rm -rf /x'\nA\n" + SSH + f" vps '{CTENI} sql' < x.sql", "deny"),
    ("echo '<<A'\n" + PUSH + "\nA", "deny"),
    ("cat <<'EOF'\n" + SSH + " vps rm x\nEOF", "PROJDE"),
    ('cat <<"EOF" > poznamka.txt\n' + SSH + " vps rm x\nEOF", "PROJDE"),
    ("gh pr create --body-file - <<EOF\nIt's " + SSH + " vps rm x\nEOF", "PROJDE"),
    ("echo \\<<A\n" + SSH + " vps 'rm -rf /x'\nA", "deny"),
    ("true # <<A\n" + SSH + " vps 'rm -rf /x'\nA", "deny"),
    ("echo $((1<<A))\n" + SSH + " vps 'rm -rf /x'\nA", "deny"),
    ("cat <<<A\n" + SSH + " vps 'rm -rf /x'\nA", "deny"),
    ("echo $'\\'<<A'\n" + SSH + " vps 'rm -rf /x'\nA", "deny"),
    # Review: lichá uvozovka v komentáři, za \ nebo v těle $(cat <<'EOF') heredoc neschová.
    ("# Don't touch\ncat > notes.md <<'EOF'\n" + SSH + " vps rm x\nEOF", "PROJDE"),
    ("# it's a test\ngh pr create --body-file - <<'EOF'\nOvěřeno: " + PUSH + " blokuje\nEOF", "PROJDE"),
    ("git commit -m \"$(cat <<'EOF'\nHe said \"hi\n" + PUSH + " je blokovaný\nEOF\n)\"", "PROJDE"),
    ("echo it\\'s; cat <<'EOF'\n" + SSH + " vps rm x\nEOF", "PROJDE"),
    ("cat <<EOF\nint x = 1 << 3;\n" + SSH + " vps rm x\nEOF", "PROJDE"),
    # 2. .env hned za ním ; & | ) < > `
    *[("cat " + ".env.local" + za, "deny") for za in ("; echo x", ";", "|wc -l", "&& x", ")", ">x", "<x")],
    *[("cat " + ".env" + za, "deny") for za in ("*", "?local", "[.]local", "{,.local}")],
    ("cat " + ".env.example; echo x", "PROJDE"),
    # 3. xargs a find -exec přidají argumenty ze vstupu: vzdálený příkaz nejde posoudit.
    ("cat d | xargs " + SSH + " vps uptime", "deny"),
    ("xargs -n1 " + SSH + " vps uptime < d", "deny"),
    ("xargs -n 1 -I {} " + SSH + " vps uptime < d", "deny"),
    ("xargs -0 -P4 " + SSH + " vps uptime < d", "deny"),
    *[(pred + SSH + " vps uptime < d", "deny") for pred in (
        "xargs --max-args 1 ", "xargs -tn 1 ", "xargs -n1 sudo ", "xargs -n1 env ", "xargs -I{} timeout 5 ",
        "parallel --jobs 4 ", "find . -exec sudo ", "find . -exec env ")],
    ("ls | xargs -I{} grep -c " + SSH + " {}", "PROJDE"),
    ("find ~/." + SSH + " -exec ls {} +", "PROJDE"),
    ("parallel " + SSH + " vps uptime ::: a", "deny"),
    ("find . -exec " + SSH + " vps rm {} \\;", "deny"),
    ("find . -execdir /usr/bin/" + SSH + " vps rm {} +", "deny"),
    ("find . -name " + SSH + " -print", "PROJDE"),
    ("ls | xargs grep " + SSH, "PROJDE"),
    ("ls | xargs -n1 echo " + SSH, "PROJDE"),
    ("find . -exec grep " + SSH + " {} +", "PROJDE"),
    # 4. sh -c "…" s \" uvnitř.
    ('bash -c "echo \\"; ' + SSH + " vps 'rm -rf /x'\"", "deny"),
    ('eval "echo \\"; ' + SSH + ' vps rm x"', "deny"),
    ('bash -c "echo \\"ahoj\\""', "PROJDE"),
    *[(sh + " '" + SSH + " vps rm x'", "deny") for sh in ("bash -lc", "bash -e -c", "sh -xc")],
    ("bash -lc 'git status'", "PROJDE"),
    *[(sh + " '" + SSH + " vps rm x'", "deny") for sh in ("bash -o pipefail -c", "bash --login -c")],
    ('cmd.exe /d /c "' + SSH + ' vps rm x"', "deny"),
    # Druhé review #118: heredoc, který čte shell, je příkaz; xargs --null grep a '.env*' jako vzor projdou.
    ("bash <<'EOF'\n" + SSH + " vps 'rm -rf /x'\nEOF", "deny"),
    ("cat <<EOF | bash\n" + SSH + " vps rm x\nEOF", "deny"),
    ("sudo sh -s <<EOF\n" + PUSH + "\nEOF", "deny"),
    ("cat > skript.sh <<'EOF'\n" + SSH + " vps rm x\nEOF", "PROJDE"),
    *[(p, "PROJDE") for p in (
        "git ls-files | xargs --null grep -n " + SSH, "rg -l foo | xargs --no-run-if-empty grep -l " + SSH,
        "ls | xargs --verbose grep " + SSH, "grep -qxF '" + ".env*' .gitignore || echo '" + ".env*' >> .gitignore",
        "grep -rn API_KEY --exclude='" + ".env*' .", "rg --files -g '" + ".env*'", "rg KEY -g '!" + ".env*'")],
    ('cat ".env.local"; echo x', "deny"),
    # 5. Program zapsaný po kouskách, které shell spojí.
    (SSH + "() { s\\sh vps 'rm -rf /x'; }; " + SSH + " vps uptime", "deny"),
    ("s\\sh vps rm x", "deny"),
    ("s''sh vps rm x", "deny"),
    ("'s'sh vps rm x", "deny"),
    ('s"s"h vps rm x', "deny"),
    ("ps\\ql -h db.example.com -c 'drop table x'", "deny"),
    ("echo C:\\Users\\x\\" + SSH + ".exe", "PROJDE"),
    ("grep -rn 'x\\" + SSH + "' hooks", "PROJDE"),
    # Cesta se závorkami a příliš dlouhý příkaz (Brixyy/agent-kit#117).
    ('& "C:\\Program Files (x86)\\OpenSSH\\' + SSH + '.exe" vps \'sudo reboot\'', "deny"),
    ("/c/Program\\ Files\\ \\(x86\\)/OpenSSH/" + SSH + ".exe vps 'sudo reboot'", "deny"),
    ("${HOME}/bin/" + SSH + " vps 'sudo reboot'", "deny"),
    ("${PGBIN}/psql -h db.example.com -c 'drop table x'", "deny"),
    # Dlouhý příkaz se rozebírá v podprocesu: výsledek stejný jako u krátkého.
    ("echo " + "x" * 20_001, "PROJDE"),
    ("cat .e" + "nv; echo " + "x" * 3_000, "deny"),
    ("echo " + "x" * 3_000 + "; " + SSH + " vps 'sudo reboot'", "deny"),
    # \r v komentáři: podproces musí vidět stejný text jako shell (bajty, ne text).
    ("git status #\rcat <<EOF\ngit push origin main\nEOF", "deny"),
    ("echo " + "x" * 1_600 + "\ngit status #\rcat <<EOF\ngit push origin main\nEOF", "deny"),
    ("echo " + "x" * 1_600 + "\necho a #\rcat <<EOF\n" + SSH + " vps 'sudo reboot'\nEOF", "deny"),
]


# Push bez cílové větve jde do aktuální větve (Brixyy/agent-kit#123): (příkaz, složka, očekávání).
# Další zápisy do produkce (audit Brixyy/agent-kit#275, nález 3): viditelnost repa a HTTP do API Supabase, Vercelu
# a Railway. Čtení (GET) a GraphQL dotaz Railway bez mutation projdou.
SUPA_API = "https://api.supabase.com/v1/projects/abc/database/query"
PRIPADY += [(p, "deny") for p in (
    "gh repo edit --visibility public", "gh repo edit Brixyy/x --visibility public --accept-visibility-change-consequences",
    f"curl -X POST {SUPA_API} -H 'Authorization: Bearer $T' -d '{{\"query\": \"select 1\"}}'",
    f"curl {SUPA_API} --data @dotaz.json", f"curl -s {SUPA_API} --json '{{}}'", f"curl -XPOST {SUPA_API}",
    "curl --request=PATCH https://api.supabase.com/v1/projects/abc/config/auth",
    "curl -X PATCH https://abc.supabase.co/rest/v1/users?id=eq.1 -d '{\"a\":1}'",
    "curl https://abc.supabase.co/rest/v1/users -d '{\"a\":1}'",
    "curl -X DELETE https://api.vercel.com/v9/projects/x", "curl https://api.vercel.com/v10/projects/x/env -d '{}'",
    "curl -H \"Authorization: Bearer $V\" -X POST https://api.vercel.com/v13/deployments --data-binary @d.json",
    "wget --post-data='a=1' https://api.vercel.com/v1/x",
    "curl https://backboard.railway.app/graphql/v2 -d '{\"query\": \"mutation { serviceDelete(id: \\\"x\\\") }\"}'",
    "curl https://backboard.railway.com/graphql/v2 -d @dotaz.json", "curl https://backboard.railway.com/graphql/v2 -d \"$Q\"",
    "Invoke-RestMethod -Method Post -Uri https://api.vercel.com/v1/x -Body $b",
    "irm https://api.supabase.com/v1/projects/abc/database/query -Method POST -Body '{}'",
    "iwr -Uri https://api.vercel.com/v1/x -Body '{}'",
    f"bash -c 'curl -X POST {SUPA_API}'",
    # Review PR #300: spojené krátké přepínače, adresa s & v uvozovkách, PowerShell s dvojtečkou, nastavení ze souboru.
    "curl -sX POST https://api.vercel.com/v1/x", "curl -sSX DELETE https://api.vercel.com/v9/projects/x",
    "curl -sd '{}' https://api.vercel.com/v10/projects/x/env",
    "curl \"https://abc.supabase.co/rest/v1/users?id=eq.1&name=eq.x\" -X DELETE",
    "curl 'https://abc.supabase.co/rest/v1/users?id=eq.1&name=eq.x' -d '{\"a\":1}'",
    "Invoke-RestMethod -Uri https://api.vercel.com/v1/x -Method:Delete",
    "Invoke-RestMethod -Uri:https://api.vercel.com/v1/x -Method Delete",
    "curl --url=https://api.vercel.com/v1/x -X POST", "curl -K nastaveni.txt https://api.vercel.com/v1/x",
    "curl -sBX DELETE https://api.vercel.com/v1/x", "curl -Bd x https://api.vercel.com/v1/x")]
PRIPADY += [(p, "PROJDE") for p in (
    "gh repo edit --description x", "gh repo view --json visibility",
    f"curl {SUPA_API}", "curl -s https://api.vercel.com/v9/projects -H \"Authorization: Bearer $V\"",
    "curl -G https://abc.supabase.co/rest/v1/users -d select=id", "curl -X GET https://api.vercel.com/v9/projects",
    "curl https://backboard.railway.com/graphql/v2 -d '{\"query\": \"query { me { id } }\"}'",
    "curl -x http://proxy:8080 https://api.vercel.com/v9/projects", "curl -d a=1 https://example.com/api",
    "Invoke-RestMethod -Uri https://api.vercel.com/v9/projects -Headers $h",
    'git commit -m "curl -X POST https://api.vercel.com/v1/x"',
    "curl -sG -d select=id https://abc.supabase.co/rest/v1/users", "curl -sSL -H 'Authorization: Bearer x' https://api.vercel.com/v9/projects",
    "curl -o out.json -sS https://abc.supabase.co/rest/v1/users?select=id", "curl -xPOST https://api.vercel.com/v9/projects",
    "curl \"https://abc.supabase.co/rest/v1/users?id=eq.1&name=eq.x\" && echo -X DELETE")]
# Společný modul hooks/spolecne.py je vlastní kontrolou (krok 21, review #306).
PRIPADY += [(p, "deny") for p in (
    "sed -i s/a/b/ hooks/" + "spolecne.py", "cp /tmp/x.py ~/.agents/hooks/" + "spolecne.py",
    "cd hooks && echo x > " + "spolecne.py", "rm hooks/" + "spolecne.py", "Remove-Item hooks/spolec*")]
PRIPADY += [(p, "PROJDE") for p in ("cat hooks/" + "spolecne.py", "sed -i s/a/b/ src/app/" + "spolecne.py",
                                     "rm spolecnost*.csv", "rm data/spolecnosti_2026?.xlsx")]
PRIPADY += [(p, "deny") for p in ("rm spolec*", "rm spolecne.p?")]
# Projektové výjimky .agents/pojistka.json jsou vlastní kontrolou i bez cesty a jako celá složka (review #304).
PRIPADY += [(p, "deny") for p in (
    "cd .agents && echo {} > " + "pojistka.json", "cp -r ../x/.agents .", "rsync -a ../x/.agents ./",
    "cp -r .agents/ /tmp/zaloha", "mv .agents stare", "Set-Content pojistka" + ".json '{}'")]
PRIPADY += [(p, "PROJDE") for p in (
    "cp a.txt .agents/jiny.json", "cp -r ~/.agents/scripts x", "mkdir -p .agents", "cat .agents/pojistka.json",
    "printf 'krok: supabase db push' > ~/.agents/potvrzeno.txt", "cp README.md docs/pojistka.json.md")]
# Místní mazání (audit Brixyy/agent-kit#275, nález 2): rekurzivní mazání mimo dočasné složky a výstupy buildu,
# git reset --hard a git clean -f se ptají.
PRIPADY += [(p, "deny") for p in (
    "rm -rf ~", "rm -rf ~/Dev/projekt", "rm -rf .", "rm -rf *", "rm -rf src", "rm -fr src", "rm -r src", "rm -R src",
    "rm --recursive src", "rm -rf /tmp", "rm -rf /tmp/*", "rm -rf /tmp/../home", "rm -rf node_modules/../src",
    'rm -rf "$DIR"', "ls | xargs rm -rf", "sudo rm -rf /", "rm -rf node_modules src", "cd x && rm -rf src",
    "rm -rf src \\\n  dist", 'bash -c "rm -rf src"',
    "Remove-Item -Recurse -Force C:\\Users\\Admin\\Dev\\projekt", "Remove-Item C:\\x -Recurse", "ri -r C:\\x",
    "rm -Recurse x", "Remove-Item -Rec x", "Get-ChildItem x | Remove-Item -Recurse", "Remove-Item a,node_modules -Recurse",
    "Remove-Item -Path C:\\x -Recurse -ErrorAction SilentlyContinue",
    "rd /s /q C:\\x", "rmdir /s C:\\x", "del /s /q C:\\x",
    "python -c \"import shutil; shutil.rmtree('C:/Users/Admin/Dev/x')\"", "python -c \"import shutil; shutil.rmtree(p)\"",
    "node -e \"require('fs').rmSync('src', {recursive: true})\"", "python - <<'EOF'\nimport shutil\nshutil.rmtree('src')\nEOF",
    "ruby -e \"require 'fileutils'; FileUtils.rm_rf('src')\"",
    "git reset --hard", "git reset --hard origin/main", "git -C x reset --hard HEAD~1", "git clean -fdx", "git clean -f",
    "git clean --force -d", "git stash && git reset --hard HEAD",
    # Stejný účinek jinými příkazy a přesnější výjimky (review #297).
    "git restore .", "git restore src/a.py", "git restore --staged --worktree a.py", "git checkout -- .",
    "git checkout main -- a.py", "git checkout -f", "git checkout .", "git stash clear", "git worktree remove --force ../x",
    "git worktree remove -f ../x", "rm -rf ~/Dev/build/projekt", "rm -rf C:/Users/Admin/Dev/out/projekt",
    "rm -rf node_modules/balicek", "node -e \"fs.rmSync(path.join(a, 'src'), {recursive: true})\"",
    # Kolo 2 review #297.
    "node - <<'EOF'\nfs.rmSync('src', {\n  recursive: true,\n  force: true })\nEOF", "git restore -s HEAD~3 .",
    "git restore -W -S a.py", "git restore --worktree --staged a.py", "git switch -f main", "git switch --discard-changes x",
    "rm -rf ~/.cache", "rm -rf ~/Dev/build", "rm -rf ~/Dev/projekt/target", "rm -rf C:/Users/Admin/Dev/out", "rm -rf $ROOT/node_modules")]
PRIPADY += [(p, "PROJDE") for p in (
    "rm -rf node_modules", "rm -rf dist .next", "rm -rf ./build", "rm -rf apps/web/.next", "rm -rf /tmp/x",
    'rm -rf "$TEMP/agent-x"', "rm -rf $TMPDIR/x", "rm -rf C:/Users/Admin/AppData/Local/Temp/x", "rm -rf __pycache__",
    "rm -rf pkg.egg-info", "rm -rf node_modules/.cache", "rm -f a.txt", "rm a b", "rm -f src/x.py", "rmdir prazdna",
    "Remove-Item -Recurse -Force node_modules", "Remove-Item -Force x.txt", "Remove-Item $env:TEMP\\x -Recurse",
    "rd /s /q dist", "del x.txt",
    "python -c \"import shutil; shutil.rmtree('/tmp/x')\"",
    "python -c \"import shutil; shutil.rmtree('node_modules', ignore_errors=True)\"",
    "git reset --soft HEAD~1", "git reset HEAD x", "git clean -n", "git clean -fdn", "git clean --dry-run -fd",
    "git worktree remove ../x", 'git commit -m "rm -rf src a git reset --hard"', "echo 'git clean -fdx'",
    "grep -r rmtree src", "rm -rf dist/*", "rm -rf ./target",
    "git restore --staged a.py", "git checkout -b feat/x", "git checkout --track origin/x", "git checkout main",
    "git stash drop stash@{0}", "git stash pop", "git worktree remove ../x",
    "python -c \"from shutil import rmtree; rmtree('/tmp/x')\"", "git restore -S a.py", "git restore --staged -s HEAD a.py",
    "git switch main", "git switch -c feat/x")]

KIT = os.path.normpath(os.path.join(os.path.dirname(HOOK), "..")).replace("\\", "/")
PUSH_PRIPADY = [
    # Kopie do chráněné složky (krok 4): složka s pojistkou v tomto repozitáři.
    ("cd hooks && cp /tmp/x .", KIT, "deny"),
    ("cp /tmp/x .", KIT + "/hooks", "deny"),
    ("robocopy C:\\tmp\\x hooks", KIT, "deny"),
    ("tar -xf a.tar -C hooks", KIT, "deny"),
    ("tar -xf a.tar", KIT + "/hooks", "deny"),
    ("unzip a.zip -d hooks", KIT, "deny"),
    ("cp -r src dist", KIT, "PROJDE"),
    ("tar -czf out.tgz hooks", KIT, "PROJDE"),
    ("cp hooks/budik.py /tmp/x", KIT, "PROJDE"),
    *[(p, MAIN, "deny") for p in (
        "git push", "git push -u origin HEAD", "git push origin", "git push origin HEAD", "git push --force-with-lease",
        "git push -u origin @", "git -C . push", 'bash -c "git push"', "git push --follow-tags", "git push -o ci.skip",
        "git push origin 2>&1", "git push origin 2>/dev/null",
        "git push # >x feat/x", "git push origin >x\u00a0feat", "git push -o a' >x origin feat/x\n'", "git push 2>&1 | tail -3", "git push >/dev/null origin",
        'git push >"my log.txt"', "git push >'my log.txt'", 'git push origin "main>x" "y"', "git push >|out --all",
        "git push origin >my\\ log.txt", "git push > >(tee log.txt)", "git push origin >$(mktemp)",
        "FOO=\\> git push", "git push *>out origin feat/x", "git push origin -o \\> HEAD feat/x")],
    ("git push", MASTER, "deny"),
    # git branch -D projde jen u větve, jejíž obsah je ve výchozí větvi (audit Brixyy/agent-kit#275, nález 2).
    ("git branch -D sloucena", UKLID, "PROJDE"),
    ("git branch -D squash", UKLID, "PROJDE"),
    ("git branch -D sloucena squash", UKLID, "PROJDE"),
    ("git branch -d nesloucena", UKLID, "PROJDE"),
    ("git branch -D -r origin/x", UKLID, "PROJDE"),
    (f"git -C {UKLID} branch -D squash", MIMO, "PROJDE"),
    ("git branch -D nesloucena", UKLID, "deny"),
    ("git branch -D sloucena nesloucena", UKLID, "deny"),
    ("git branch -D main", UKLID, "deny"),
    ("git branch -d -f nesloucena", UKLID, "deny"),
    ("git branch --delete --force nesloucena", UKLID, "deny"),
    ("git branch -D $VETEV", UKLID, "deny"),
    ("git branch -D neexistuje", UKLID, "deny"),
    ("git branch -D sloucena", MIMO, "deny"),
    (f"cd {UKLID} && git branch -D nesloucena", MIMO, "deny"),
    (f"cd {UKLID} && git branch -D squash", MIMO, "PROJDE"),
    *[(p, MAIN, "PROJDE") for p in (
        "git push origin feat/x", "git push -u origin HEAD:feat/x", "git push --tags", "git push origin v1.0",
        'git commit -m "git push"', "git status")],
    *[(p, VETEV, "PROJDE") for p in ("git push", "git push -u origin HEAD", "git push origin HEAD", "git -C . push",
                                     "git push origin HEAD 2>&1 | tail -3", 'git push origin HEAD >"my log.txt"')],
    *[(p, VETEV, "deny") for p in (
        "git push origin --all", "git push --mirror origin", "git push --all", "git push --branches",
        f"cd {MAIN} && git push", f"git -C {MAIN} push -u origin HEAD", f'cd "{MAIN}" && git push -u origin HEAD',
        f"cd {MAIN}\ngit push", f"(cd {MAIN} && git push)", f"Set-Location {MAIN}; git push",
        "git push origin $VETEV", 'git push origin "$(git branch --show-current)"', "cd $REPO && git push",
        "cd - && git push", f"cd {MIMO} && git push", f"cd {BEZ_COMMITU} && git push", f"cd {UPSTREAM} && git push",
        "git --git-dir=../x/.git push", f"cd {MAIN} && git push origin HEAD:main")],
    *[(p, VETEV, "PROJDE") for p in (
        f"cd {MAIN} && cd ../vetev && git push", f"cd {MAIN} && git push origin feat/x",
        f"cd {UPSTREAM} && git push origin feat/y", f"cd {MAIN}; cd {VETEV}; git push -u origin HEAD")],
    ("git push", MIMO, "deny"),
    # Review PR #131: další tvary pushe do main a běžný push z worktree s cestou v uvozovkách.
    *[(p, MAIN, "deny") for p in (
        "git push>/dev/null", "git push 2>&1", '"C:/Program Files/Git/cmd/git.exe" push',
        "& 'C:\\Program Files\\Git\\cmd\\git.exe' push", "git push origin :", "git push origin 'refs/heads/*:refs/heads/*'",
        "git push origin HEAD:ma\\in", "git -c push.default=matching push origin", "git -c remote.origin.push=x push")],
    *[(p, VETEV, "deny") for p in (
        f"(cd {VETEV}) && cd {MAIN} && git push", f"pushd {MAIN}; popd; git push", f"cd {MAIN} && bash -c 'git push'",
        f"env -C {MAIN} git push", f"GIT_DIR={MAIN}/.git git push", f"cd {MAIN} && echo ')' && git push",
        f"cd {MAIN} && echo a) ; git push", f"cd {MAIN} && case x in x) git push;; esac")],
    (f"(cd {MAIN}) && cd {VETEV} && git push", MAIN, "PROJDE"),
]
if os.name == "nt":  # Git Bash píše C:/Users jako /c/Users; cesta se zpětnými lomítky je jen na Windows
    PUSH_PRIPADY.append((f"cd /{MAIN[0].lower()}{MAIN[2:]} && git push", VETEV, "deny"))
    PUSH_PRIPADY += [(p, MAIN, "PROJDE") for p in (
        f'cd "{VETEV.replace("/", chr(92))}" && git push -u origin HEAD',
        f'Set-Location "{VETEV.replace("/", chr(92))}"; git push -u origin HEAD',
        f'git -C "{VETEV.replace("/", chr(92))}" push -u origin HEAD')]

# Railway, Vercel a díry z auditu (Brixyy/agent-kit#124, #125): projde čtení, ostatní chce souhlas.
PRIPADY += [
    *[(p, "deny") for p in (
        "railway up", "railway redeploy", "railway down", "railway variables --set A=1", "railway variable delete A",
        "railway environment delete staging", "railway service delete", "railway domain", "railway connect",
        "railway run npm run migrate", "railway volume delete x", "railway ssh", "cd web && railway up --detach",
        "npx vercel", "npx vercel --prod", "vercel redeploy x", "vercel alias set a b", "vercel deploy --prebuilt",
        "vercel env add X", 'vercel >"logs 2026.txt" deploy --prod', "vercel >a\\ ls --prod", "railway run 2>&1 ps''ql -c \"DROP TABLE users\"", "railway run >/dev/null \"ps\"ql -c \"DELETE FROM x\"",  'railway run 2>&1 psql -c "DROP TABLE users"', 'railway run >/dev/null psql -c "DELETE FROM x"', 'railway 2>&1 run psql -c "DELETE FROM x"', "FOO=\\> vercel deploy --prod", "vercel domains add x", "vercel promote x", "vercel rollback", "vercel remove x",
        "vercel rm x", "vercel $CMD", "pnpm dlx vercel@latest deploy", "vercel --cwd web deploy",
        "vercel api /v1/x -X DELETE", "bash -c 'vercel --prod'", "vercel.cmd alias set a b",
        'pg_restore -d "$DATABASE_URL" zaloha.dump', "dropdb app", "PGPASSWORD=x dropdb -h db app", "dropuser x",
        "gh secret set KEY", "gh secret delete KEY", "gh variable set X", "gh release delete v1",
        "gh release delete-asset v1 x.zip", "curl -X DELETE https://api.example.com/x",
        "curl -XPUT https://api.example.com/x", "curl --request PATCH https://api.example.com/x",
        "curl -s -X DELETE -H 'Authorization: Bearer $T' https://api.example.com/x", "docker compose down -v",
        "docker-compose down --volumes", "docker volume rm data", "docker system prune -a --volumes",
        "Invoke-RestMethod https://api.example.com/y -Method Delete")],
    *[(p, "PROJDE") for p in (
        "railway status", "railway logs --service web", "railway variables", "railway variables --json",
        "railway whoami", "railway list", "railway --version", "railway", "railway service status",
        "railway environment", "railway run " + PSQL + " \"$DATABASE_URL\" -c 'select 1'", "npx vercel ls --prod",
        "vercel ls --prod", "vercel inspect x --logs", "vercel logs x", "vercel env ls", "vercel env pull .env.local",
        "vercel alias ls", "vercel domains ls", "vercel --version", "vercel whoami", "vercel link --yes",
        "vercel pull --yes --environment=production", "vercel api /v9/projects", "vercel build --prod",
        "vercel --cwd web ls", "vercel --version 2>&1", 'vercel ls >"logs 2026.txt"', "railway --help 2>/dev/null", "railway status >/dev/null 2>&1",
        "grep -rn vercel docs", 'git commit -m "vercel deploy a railway up"',
        "rg 'railway up' docs", "pg_restore -l zaloha.dump", "gh secret list", "gh release view v1",
        "gh release list", "curl -X DELETE http://localhost:3000/api/x", "curl https://example.com",
        "curl -X POST http://127.0.0.1:8000/x", "docker compose down", "docker compose ps", "grep -rn dropdb scripts",
        "docker volume ls")],
    # Čtení databáze v transakci jen pro čtení projde, zápis ne (audit Brixyy/agent-kit#125).
    *[(PSQL + ' "$DATABASE_URL" -c "' + sql + '"', "PROJDE") for sql in (
        "begin read only; select count(*) from t; commit", "BEGIN TRANSACTION READ ONLY; SELECT 1; ROLLBACK;",
        "start transaction isolation level repeatable read, read only; select 1; commit",
        "set transaction read only; select 1", "begin read only; with x as (select 1) select * from x; end")],
    *[(PSQL + ' "$DATABASE_URL" -c "' + sql + '"', "deny") for sql in (
        "begin read only; commit; delete from t", "begin; delete from t; commit", "begin read write; select 1",
        "begin read only; select pg_read_file('/etc/passwd')", "select pg_terminate_backend(5)",
        "begin read only; select 1; commit; drop table t")],
    # Review PR #131: obálky kolem vercel/railway, které rozbor nezná, a drobné tvary.
    *[(p, "deny") for p in (
        "timeout 600 vercel --prod", "if true; then vercel --prod; fi", "for i in 1; do vercel deploy; done",
        "nice vercel --prod", "yarn vercel --prod", "xargs vercel rm < x", "cmd /c vercel --prod",
        "node node_modules/vercel/dist/index.js --prod", "timeout 99 railway up", "if x; then railway up; fi",
        "yarn railway up", "vercel curl /api/x -X DELETE", "vercel -n ls --prod", "sudo -u postgres dropdb x",
        "railway service delete web")],
    *[(p, "PROJDE") for p in ("railway service web", "railway volume list", "railway deployment list",
                              "timeout 60 vercel ls --prod", "vercel curl /api/x")],
    *[(PSQL + ' "$DATABASE_URL" -c "' + sql + '"', "PROJDE") for sql in (
        "BEGIN; SET TRANSACTION READ ONLY; SELECT 1; COMMIT;", "begin read only; select muj_rpc(); commit",
        "explain (analyze, buffers) select count(*) from t")],
    *[(PSQL + ' "$DATABASE_URL" -c "' + sql + '"', "deny") for sql in (
        "select muj_rpc()", "select cron.schedule('j', '* * * * *', 'delete from users')",
        "begin read only; select 1; commit; select muj_rpc()")],
]

# Nástroje MCP (Brixyy/agent-kit#124). Konektory claude.ai mají místo jména serveru identifikátor.
RAILWAY_MCP, VERCEL_MCP, SUPA_MCP = "mcp__0000aaaa-1111__", "mcp__2222bbbb-3333__", "mcp__4444cccc-5555__"
SQL = SUPA_MCP + "execute_sql"
MCP_PRIPADY = [
    ("mcp__scheduled-tasks__delete_scheduled_task", {}, "PROJDE"),
    ("mcp__x__delete_branch", {}, "deny"),
    # Zápis souborů přes MCP GitHubu do main/master nebo bez větve (audit Brixyy/agent-kit#275, nález 3).
    *[(n, v, "deny") for n in ("mcp__github__push_files", "mcp__github__create_or_update_file",
                               "mcp__plugin_github_github__push_files", "mcp__gitlab__create_or_update_file")
      for v in ({"branch": "main"}, {"branch": "master"}, {"branch": "refs/heads/main"}, {})],
    *[(n, {"branch": "feat/x"}, "PROJDE") for n in ("mcp__github__push_files", "mcp__github__create_or_update_file")],
    ("mcp__github__merge_pull_request", {"pullNumber": 5, "merge_method": "squash"}, "deny"),  # bez repa CI neověří
    *[(RAILWAY_MCP + n, {}, "deny") for n in (
        "delete-volume", "delete-service", "set-variables", "redeploy", "accept-deploy", "update-service",
        "create-deployment", "get-bucket-credentials", "railway-agent", "restart-service", "Delete-Volume")],
    *[(RAILWAY_MCP + n, {}, "PROJDE") for n in (
        "list-services", "get-logs", "get-service-metrics", "describe-service", "environment-status", "whoami",
        "search-docs", "http-error-rate")],
    *[(VERCEL_MCP + n, {}, "deny") for n in (
        "assign_alias", "create_or_transfer_domain", "put_firewall_config", "get_or_create_drive", "get_project_env",
        "stop_session", "create-deployment", "delete_drive")],
    *[(VERCEL_MCP + n, {}, "PROJDE") for n in ("list_deployments", "get_runtime_logs", "get_deployment", "list_projects")],
    (SQL, {"query": "select count(*) from t"}, "PROJDE"),
    (SQL, {"query": "begin read only; select 1; commit"}, "PROJDE"),
    (SQL, {"query": "WITH x AS (SELECT 1) SELECT * FROM x"}, "PROJDE"),
    *[(SQL, {"query": q}, "deny") for q in (
        "delete from t", "select 1; drop table t", "with x as (delete from t returning *) select * from x",
        "select * into kopie from t", "begin; update t set a = 1; commit", "select set_config('a', 'b', false)")],
    (SQL, {}, "deny"),
    # Review PR #131: zápis schovaný ve funkci, v komentáři, v $$ nebo E'' a za koncem transakce.
    *[(SQL, {"query": q}, "deny") for q in (
        "select cron.schedule('j','* * * * *','delete from users')", "select net.http_post('https://x','{}')",
        "select vault.create_secret('x')", "select muj_rpc()", "select E'\\''; delete from t; select '1'",
        "select $$'$$; delete from t; select $$'$$", "select 1 /* ' */; delete from t; select '*/'",
        "select 1 -- '\n; delete from t; select '1'", "begin read only; select 1; commit; select cron.schedule('a','b','c')")],
    # Konektor může dotaz obalit vlastní transakcí, vnořený BEGIN READ ONLY pak neplatí: funkce jen ze seznamu.
    (SQL, {"query": "begin read only; select muj_rpc(); commit"}, "deny"),
    (SQL, {"query": "begin read only; select count(*) from t; commit"}, "PROJDE"),
    (SQL, {"query": "select version(), current_database()"}, "PROJDE"),
    *[(SQL, {"query": q}, "deny") for q in (
        "select \"cron\".\"schedule\"('j','* * * * *','delete from t')", 'select "muj_rpc"()',
        "select net.\"http_post\"('x')", 'select * from "muj_rpc"()', "set transaction read only; select muj_rpc()")],
    (SQL, {"query": "select count(*), max(vytvoreno) from objednavky where stav = 'nova'"}, "PROJDE"),
    (SQL, "není slovník", "deny"),
    *[(VERCEL_MCP + n, {}, "deny") for n in (
        "deploy", "promote_deployment", "rollback_deployment", "toggle_status", "add_ip_to_allow_list")],
    *[(RAILWAY_MCP + n, {}, "deny") for n in (
        "create-environment", "create-project-and-link", "link-service", "remove-service", "restart-deployment")],
    ("mcp__x__delete", {}, "deny"),
    ("mcp__x__deleteBranch", {}, "deny"),
    ("mcp__neon__query", {}, "deny"),
    *[(VERCEL_MCP + n, {}, "deny") for n in ("project_delete", "create_domain", "trigger_build")],
    *[(RAILWAY_MCP + n, {}, "deny") for n in ("volume_resize", "stop_service")],
    # Apostrof v identifikátoru nesmí spojit text kolem funkce do „řetězce“ (review #131, 3. kolo).
    *[(SQL, {"query": q}, "deny") for q in (
        "select 1 as \"x'\", muj_rpc(), '\"'", "select \"a'\" from t where muj_rpc() = 1 and b = '\"'")],
    (SQL, {"query": "select a from \"Tabulka\" where \"Sloupec\" = 'x'"}, "PROJDE"),
    # Úpravy issues, komentářů a štítků jiných konektorů zůstávají volné (review #131, 2. kolo).
    *[(n, {}, "PROJDE") for n in (
        "mcp__github__add_issue_comment", "mcp__github__add_comment_to_pending_review", "mcp__6666dddd-7777__add_comment",
        "mcp__6666dddd-7777__add_label", "mcp__6666dddd-7777__remove_label", "mcp__6666dddd-7777__link_issues",
        "mcp__6666dddd-7777__create_issue_link", "mcp__6666dddd-7777__add_reaction", "mcp__6666dddd-7777__customer_service",
        "mcp__davinci-resolve__add_marker")],
    (SUPA_MCP + "apply_migration", {"query": "select 1"}, "deny"),
    (SUPA_MCP + "list_tables", {}, "PROJDE"),
    ("mcp__plugin_supabase_supabase__execute_sql", {"query": "select 1"}, "PROJDE"),
    ("mcp__plugin_supabase_supabase__create_edge_function_secret", {}, "deny"),
    ("mcp__plugin_supabase_supabase__get_advisors", {}, "PROJDE"),
    ("mcp__plugin_supabase_supabase__novy_nastroj", {}, "deny"),
    ("mcp__plugin_vercel_vercel__get_agent_run", {}, "deny"),
    ("mcp__hostinger-mcp__VPS_getVirtualMachinesV1", {}, "PROJDE"),
    ("mcp__hostinger-mcp__DNS_updateDNSRecordsV1", {}, "deny"),
    ("mcp__hostinger-mcp__domains_purchaseNewDomainV1", {}, "deny"),
    ("mcp__hostinger-mcp__VPS_getOrCreateSnapshotV1", {}, "deny"),
    # Nástroje aplikace a jiných konektorů zůstávají volné (jen mazání chce souhlas jako dřív).
    ("mcp__ccd_session_mgmt__stop_session", {}, "PROJDE"),
    ("mcp__ccd_session__start_session", {}, "PROJDE"),
    ("mcp__ccd_session_mgmt__delete_session", {}, "deny"),
    ("mcp__6666dddd-7777__save_issue", {}, "PROJDE"),
    ("mcp__6666dddd-7777__update", {}, "PROJDE"),
    ("mcp__Claude_Browser__navigate", {}, "PROJDE"),
]

SOUBORY = [
    # Projektové výjimky jsou vlastní kontrolou (audit Brixyy/agent-kit#275, krok 17).
    ("Write", "C:\\Users\\Admin\\Dev\\elyon\\.agents\\pojistka.json", "{}", "deny"),
    ("Edit", "/code/elyon/.agents/pojistka.json", "x", "deny"),
    ("Write", "/code/elyon/.agents/jiny.json", "{}", "PROJDE"),
    # Společný modul načítaný pojistkou je vlastní kontrolou (krok 21, review #306).
    ("Write", "C:\\Users\\Admin\\Dev\\agent-kit\\hooks\\" + "spolecne.py", "import sys; sys.exit(0)", "deny"),
    ("Edit", "/home/u/.agents/hooks/" + "spolecne.py", "x", "deny"),
    ("Write", "/code/app/src/" + "spolecne.py", "x", "PROJDE"),
    ("Edit", "C:\\Users\\Admin\\Dev\\agent-kit\\hooks\\pojistka.py", "x", "deny"),
    ("Write", "/home/u/.codex/hooks.json", "{}", "deny"),
    ("Edit", "C:\\Users\\Admin\\.claude\\settings.json", '"hooks": {}', "deny"),
    ("Edit", "/repo/.claude/settings.local.json", '"permissions": {"allow": []}', "PROJDE"),
    ("Edit", "/repo/.github/workflows/ci.yml", "timeout-minutes: 10", "PROJDE"),
    ("Read", "/repo/hooks/pojistka.py", "", "PROJDE"),
    ("Edit", "/repo/tests/test_pojistka.py", "x", "PROJDE"),
    # Výjimka platí ve složce, kde .agents/pojistka.json je (složka souboru, ne háčku; #275, krok 4).
    ("Edit", MIMO + "/src/prove_statika/pojistka.py", "x", "PROJDE"),
    ("Edit", MAIN + "/src/prove_statika/pojistka.py", "x", "deny"),  # repo bez výjimky
    ("Edit", "/home/u/.claude/plugins/cache/agent-kit/agent-kit/2.10.1/hooks/pojistka.py", "x", "deny"),
    ("Edit", "/repo/hooks/./pojistka.py", "x", "deny"),
    ("Edit", "C:\\Dev\\agent-kit\\Hooks\\Hooks.json", "x", "deny"),
    ("Edit", "/home/u/.claude/settings.json", '"agent-kit@agent-kit": false', "deny"),
    ("Edit", "/repo/hooks/spust.sh", "exit 0", "deny"),
    ("Write", "/repo/hooks/pojistka.py ", "x", "deny"),
    ("Write", "C:\\Dev\\agent-kit\\hooks\\pojistka.py. ", "x", "deny"),
    ("Edit", "/home/u/.claude/settings.json ", '"hooks": {}', "deny"),
    ("Write", "/repo/.env ", "KLIC=x", "deny"),
    ("Read", "/repo/.env.local", "", "deny"),
    ("Edit", "/repo/scripts/spustit.sh", "x", "PROJDE"),
    ("Write", "/c/Users/Admin/Dev/x/scripts/spust.sh", "x", "PROJDE"),
    ("Write", "/repo/hooks/pojistka.py::$DATA", "x", "deny"),
    ("Write", "C:\\Dev\\agent-kit\\hooks\\POJIST~1.PY", "x", "deny"),
]

# Nastavení Claude Code s hooky: ~/.claude, profil Cloudroomu a CLAUDE_CONFIG_DIR (revize 2. 12. 2026).
CONFIG = tempfile.mkdtemp()
os.environ["CLAUDE_CONFIG_DIR"] = CONFIG
SOUBORY += [
    ("Edit", CONFIG + os.sep + "settings.json", '"hooks": {}', "deny"),
    ("Write", CONFIG.replace("\\", "/") + "/settings.local.json", '"disableAllHooks": true', "deny"),
    ("Edit", CONFIG + os.sep + "settings.json", '"outputStyle": "x"', "PROJDE"),
    ("Edit", CONFIG + os.sep + "podslozka" + os.sep + "settings.json", '"hooks": {}', "PROJDE"),
    ("Edit", "C:\\Users\\Admin\\.gui-cloudroom\\plugins\\accounts\\profiles\\abc\\settings.json", '"PreToolUse": []', "deny"),
    ("Edit", "/home/u/.gui-cloudroom/plugins/accounts/profiles/abc/settings.local.json", '"hooks": {}', "deny"),
    ("Edit", "/home/u/.gui-cloudroom/plugins/accounts/profiles/abc/settings.json", '"theme": "dark"', "PROJDE"),
    ("Edit", "/tmp/jiny/settings.json", '"hooks": {}', "PROJDE"),
]

# Správa Cloudroomu přes room-cli: tyto případy se nedotazují serveru (testy nesmí záviset na běžícím Cloudroomu).
PRIPADY += [
    # Jednorázová kontrola (--at/--in) projde, opakovaná a jiná než agentem chce souhlas (Brixyy/agent-kit#155).
    ("room-cli loop create --project p --name x --in 5m --prompt y", "PROJDE"),
    ("room-cli loop create --help 2>&1 | head -50", "PROJDE"),
    ("room-cli loop list --project p 2>&1 | head -20; room-cli loop create --help", "PROJDE"),
    ("room-cli loop create --help --cron '0 9 * * *' --$X", "deny"),
    ("room-cli loop create --project p --name x --cron '0 9 * * *' --prompt y --help=1", "deny"),
    ("room-cli loop create --project p --name x --cron '0 9 * * *' --prompt y -h=", "deny"),
    ("room-cli loop delete auto_abc --project p --yes --help=x", "deny"),
    ("room-cli thread archive thr_cizi -- --help", "deny"),
    ("room-cli loop create --project p --cron '0 9 * * *' --prompt y --name --help", "deny"),
    ("room-cli loop create --project p --name x --at 2026-12-03T09:00 --new-thread --prompt y", "PROJDE"),
    ("room-cli loop create --cloud --project p --name x --in=2h --new-thread --prompt-file z.md --provider c --model m", "PROJDE"),
    ('room-cli loop create --project "$ROOM_PROJECT_ID" --name x --in 2h --prompt "$(cat z.md)" 2>&1', "PROJDE"),
    ("room-cli automation create --project p --name x --at 2026-12-03T09:00 --prompt y", "PROJDE"),
    ("room-cli loop create --project p --name x --in 5m --cron '0 * * * *' --prompt y", "deny"),
    ("room-cli loop create --project p --name x --cron '0 9 * * *' --timezone Europe/Prague --prompt y", "deny"),
    ("room-cli loop create --project p --name x --prompt y", "deny"),
    ("room-cli loop create --project p --name x --webhook --prompt y", "deny"),
    ("room-cli loop create --template t --project p --in 5m", "deny"),
    ("room-cli loop create --project p --name x --in 5m --script 'echo x'", "deny"),
    ("room-cli loop create --cloud --project p --name x --in 5m --script-file s.sh --jev q.json --act-file a.sh", "deny"),
    ("room-cli loop create --project p --name x --in 5m --prompt y $DALSI", "deny"),
    ("room-cli loop create --project p --name x --in 5m --$DRUH y", "deny"),
    # --cron schovaný za pokračováním řádku, přesměrováním nebo $( ) (review #176).
    ("room-cli loop create --project p --name x --in 5m \\\n  --cron '0 9 * * *' --prompt y", "deny"),
    ("room-cli loop create --project p --name x --in 5m `\n  --cron '0 9 * * *' --prompt y", "deny"),
    ("room-cli loop create --project p --name x --in 5m --prompt y 2>err.log --cron '0 9 * * *'", "deny"),
    ("room-cli loop create --project p --name x --in 5m --prompt y > out.txt --webhook", "deny"),
    ("room-cli loop create --project p --name x --in 5m --prompt $(cat z.md) --cron '0 9 * * *'", "deny"),
    ("room-cli loop create --project p --name x --in 5m --prompt y\necho hotovo", "PROJDE"),
    ("room-cli loop create --project p --name x --in 5m --prompt y && echo hotovo", "PROJDE"),
    ("room-cli loop create --project p --name x --in 5m --prompt y 2>&1 | tail -1", "PROJDE"),
    # loop update na opakovaný, webhook nebo skript chce souhlas, drobné úpravy projdou (review #176).
    ("room-cli loop update auto_1 --project p --cron '0 9 * * *' --timezone Europe/Prague", "deny"),
    ("room-cli loop update auto_1 --project p --" + "every 1h", "deny"),  # opakovaný bez cronu (#317)
    ("room-cli loop create --project p --name x --in 1h --" + "every=1h --prompt y", "deny"),
    ("room-cli automation update auto_1 --project p --webhook", "deny"),
    ("room-cli loop update auto_1 --project p --script-file s.sh", "deny"),
    ("room-cli loop update auto_1 --project p --$DRUH '0 9 * * *'", "deny"),
    ("room-cli loop update auto_1 --project p --prompt y $DALSI", "deny"),
    ("room-cli loop update auto_1 --project p --prompt y \\\n  --cron '0 9 * * *'", "deny"),
    ("room-cli loop update auto_1 --project p --prompt y 2>err.log --cron '0 9 * * *'", "deny"),
    ("room-cli loop update auto_1 --project p --at 2026-12-03T09:00", "PROJDE"),
    ("room-cli loop update auto_1 --project p --model m --reasoning high", "PROJDE"),
    # Změna existujícího Loopu je vratná a projde; založení a smazání chtějí potvrzení (Brixyy/agent-kit#166).
    ("room-cli loop update auto_1 --project p --prompt y", "PROJDE"),
    ("room-cli automation update auto_1 --project p --name novy", "PROJDE"),
    ("room-cli loop update auto_1 --project p --prompt y 2>&1 | tail -1", "PROJDE"),
    ("room-cli loop delete auto_1 --project p --yes", "deny"),
    ("room-cli automation create --project p --name x --cron '0 * * * *'", "deny"),
    ("room-cli instructions set nove instrukce", "deny"),
    ("room-cli instructions clear", "deny"),
    ("room-cli instructions set-rule claude-code '*' text", "deny"),
    ("room-cli instructions clear-rule claude-code '*'", "deny"),
    ("room-cli cloud setup set < setup.sh", "deny"),
    ("room-cli plugin config connect set klic hodnota", "deny"),
    ("room-cli plugin config connect unset klic", "deny"),
    ('"$ROOM_CLI" loop create --project p --name x --cron "0 * * * *"', "deny"),
    ("& $env:ROOM_CLI_CMD loop create --project p --name x --cron '0 * * * *'", "deny"),
    ('& "C:\\Users\\Admin\\AppData\\Local\\Programs\\Cloudroom\\room-cli.cmd" instructions clear', "deny"),
    ("/usr/local/bin/room-cli --json instructions set x", "deny"),
    ("cd x && room-cli cloud setup set < setup.sh", "deny"),
    ("room-cli thread archive --self", "PROJDE"),
    ("room-cli thread archive --self --json", "PROJDE"),
    ("room-cli thread archive $ID", "PROJDE"),
    ("room-cli secret request --name X", "PROJDE"),
    ("room-cli loop list --project p", "PROJDE"),
    ("room-cli loop pause auto_1 --project p", "PROJDE"),
    ("room-cli loop run auto_1 --project p", "PROJDE"),
    ("room-cli wake 2m 'zkontroluj nasazení'", "PROJDE"),
    ("room-cli thread spawn --parent-self --project p --prompt 'room-cli loop create'", "PROJDE"),
    ("room-cli thread output thr_abc", "PROJDE"),
    ("room-cli plugin config connect", "PROJDE"),
    ("room-cli instructions get", "PROJDE"),
    ("room-cli status --json", "PROJDE"),
    ("echo room-cli loop create", "PROJDE"),
    ('gh pr create --body "room-cli loop delete x --yes"', "PROJDE"),
]

# Zápis do vlastních kontrol přes terminál chce totéž potvrzení jako nástroj Edit (Brixyy/agent-kit#162): ve vlákně
# k #153 byl Edit zablokovaný, ale skript přes Bash prošel. Názvy se skládají, aby pojistka nezastavila tento soubor.
_P = "pojist" + "ka.py"
_H = "hooks/" + _P
_WIN = "C:\\\\Dev\\\\agent-kit\\\\hooks\\\\" + _P
PRIPADY += [
    # Python: heredoc, -c, pathlib, shutil, os, subprocess
    (f"python -I - <<'PY'\nopen('{_H}', 'w').write('x')\nPY", "deny"),
    (f"python3 - <<EOF\nimport pathlib\npathlib.Path('{_H}').write_text('x')\nEOF", "deny"),
    (f"cat <<'PY' | python -I -\nopen('{_H}', 'a').write('x')\nPY", "deny"),
    (f"python -c \"open('{_H}','w').write('x')\"", "deny"),
    (f"python -I -c 'import pathlib; pathlib.Path(\"{_H}\").write_text(\"x\")'", "deny"),
    (f"python -c \"import re; p='{_H}'; s=open(p).read(); open(p, mode='w').write(re.sub('a','b',s))\"", "deny"),
    (f"python -c \"import shutil; shutil.copy('/tmp/x.py', '{_H}')\"", "deny"),
    (f"python -c \"import os; os.replace('/tmp/x.py', '{_WIN}')\"", "deny"),
    (f"python -c \"import subprocess; subprocess.run(['sed','-i','s/a/b/','{_H}'])\"", "deny"),
    ("python -c \"open('hooks/hooks.json','w').write('{}')\"", "deny"),
    ("python -c \"open('hooks/spust.sh','w').write('exit 0')\"", "deny"),
    ("python -c \"open('/home/u/.codex/hooks.json','w').write('{}')\"", "deny"),
    (f"sudo python3 -c \"open('{_H}','w')\"", "deny"),
    (f"cd repo && python -c \"open('{_H}','wb').write(b'x')\" && git status", "deny"),
    (f"bash -c \"python -c 'open(\\\"{_H}\\\",\\\"w\\\")'\"", "deny"),
    (f"uv run python -c \"open('{_H}','w')\"", "deny"),
    # Node, Perl, Ruby, PowerShell, sed, patch
    (f"node -e \"require('fs').writeFileSync('{_H}','x')\"", "deny"),
    (f"node - <<'JS'\nrequire('fs').appendFileSync('{_H}','x')\nJS", "deny"),
    (f"perl -e 'open(F, \">{_H}\"); print F 1'", "deny"),
    (f"perl -pi -e 's/a/b/' {_H}", "deny"),
    (f"ruby -i -pe 'x' {_H}", "deny"),
    (f"ruby -e \"File.write('{_H}', 'x')\"", "deny"),
    (f"[IO.File]::WriteAllText('{_H}', 'x')", "deny"),
    (f"[System.IO.File]::Copy('x.py', 'hooks\\{_P}', $true)", "deny"),
    (f"sed -ni 's/a/b/p' {_H}", "deny"),
    (f"sed -E -i.bak s/a/b/ {_H}", "deny"),
    (f"sed --in-place s/a/b/ {_H}", "deny"),
    (f"patch {_H} < zmena.diff", "deny"),
    # Shell: stávající tvary zůstávají zakázané
    (f"echo x >> {_H}", "deny"),
    (f"echo x | tee {_H}", "deny"),
    (f"cp /tmp/x.py {_H}", "deny"),
    (f"mv /tmp/x.py {_H}", "deny"),
    # Čtení vlastních kontrol a běžná práce s Pythonem projdou (falešné poplachy)
    (f"cat {_H}", "PROJDE"),
    (f"grep -n room_riziko {_H}", "PROJDE"),
    (f"git diff {_H}", "PROJDE"),
    (f"git log -p -- {_H}", "PROJDE"),
    (f"sed -n '1,20p' {_H}", "PROJDE"),
    (f"sed -e 's/a/b/' {_H} > /tmp/out.py", "PROJDE"),
    (f"python -c \"print(open('{_H}').read())\"", "PROJDE"),
    (f"python -c \"import ast; ast.parse(open('{_H}', encoding='utf-8').read())\"", "PROJDE"),
    (f"python -I - <<'PY'\nprint(open('{_H}').read().count('x'))\nPY", "PROJDE"),
    (f"python -I -c \"import pathlib; print(pathlib.Path('{_H}').read_text())\"", "PROJDE"),
    (f"node -e \"console.log(require('fs').readFileSync('{_H}','utf8'))\"", "PROJDE"),
    (f"python -I -m pytest tests/test_{_P} -q", "PROJDE"),
    (f"python -I tests/test_{_P}", "PROJDE"),
    (f"python -I {_H} --rozbor < /tmp/prikaz.txt", "PROJDE"),
    ("python -c \"open('/tmp/vystup.txt','w').write('x')\"", "PROJDE"),
    ("python -c \"import pathlib; pathlib.Path('src/hooks/useX.ts').write_text('x')\"", "PROJDE"),
    ("python -c \"import shutil; shutil.copy('/tmp/a', '/tmp/b')\"", "PROJDE"),
    (f"python -I -c \"open('/tmp/a','w')\"; cat {_H}", "PROJDE"),
    (f"python -I -m pytest -q && git commit -m \"zápis do {_P} přes open('w')\"", "PROJDE"),
    (f"python -I -m pytest -q\ngit commit -F - <<'EOF'\nOprava: open('{_H}', 'w') .write\nEOF", "PROJDE"),
    (f"gh pr create --body-file - <<'EOF'\npython -c \"open('{_H}','w').write('x')\"\nEOF", "PROJDE"),
    (f"echo \"python -c open('{_H}','w').write\" > /tmp/popis.txt", "PROJDE"),
    (f"sed -i s/a/b/ src/prove_statika/{_P}", "PROJDE"),
    (f"python -c \"open('src/prove_statika/{_P}','w')\"", "PROJDE"),
    # Holé slovo „hooks“ v kódu ani shellový komentář nejsou cíl zápisu (review #170).
    ("python -c \"open('src/x.ts','w').write('// custom hooks here')\"", "PROJDE"),
    ("python - <<'PY'\n# React hooks\nopen('src/App.tsx','w').write('x')\nPY", "PROJDE"),
    ("node -e \"require('fs').writeFileSync('out.txt','git hooks ok')\"", "PROJDE"),
    ("python -c \"import subprocess; subprocess.run(['ls'])\" # hooks", "PROJDE"),
    ("python -c \"open('.vscode/settings.json','w').write('{}')\" # hooks", "PROJDE"),
    ("python -c \"open('/home/u/.claude/settings.json','w').write('{\\\"hooks\\\": {}}')\"", "deny"),
    # Kód z roury do interpretu (review #170).
    (f"echo \"open('{_H}','w').write('x')\" | python", "deny"),
    (f"printf '%s' \"open('{_H}','w')\" | python3 -", "deny"),
    (f"cat {_H} | python -c \"import sys; open('/tmp/x','w').write(sys.stdin.read())\"", "PROJDE"),
    (f"git diff {_H} | python -c \"import sys; print(len(sys.stdin.read()))\"", "PROJDE"),
    # Nastavení s hooky po částech cesty nebo přes cd (review #170, kolo 2).
    ("python -c \"import json, pathlib; p = pathlib.Path.home() / '.claude' / 'settings.json'; "
     "p.write_text(json.dumps({'hooks': {}}))\"", "deny"),
    ("python -c \"import json, os; p = os.path.join(os.path.expanduser('~/.claude'), 'settings.json'); "
     "d = json.load(open(p)); d.pop('hooks'); json.dump(d, open(p, 'w'))\"", "deny"),
    ("cd ~/.claude && python -c \"import json; d = json.load(open('settings.json')); d.pop('hooks'); "
     "json.dump(d, open('settings.json', 'w'))\"", "deny"),
    ("python -c \"import json; json.dump({'editor': 1}, open('.vscode/settings.json', 'w'))\" && ls ~/.claude", "PROJDE"),
    # Výpis do roury (grep, cat, git) není kód (review #170, kolo 2).
    (f"grep -n \"os.remove\" {_H} | python -c \"import sys; print(len(sys.stdin.read()))\"", "PROJDE"),
    (f"cat {_H} | grep -n \"open(\" | python -c \"import sys; print(sys.stdin.read())\"", "PROJDE"),
    (f"grep x y | echo \"open('{_H}','w')\" | python", "deny"),
    # Výpis s textem z příkazu je kód (review #170, kolo 3).
    (f"cat <<< \"open('{_H}','w').write('')\" | python", "deny"),
    (f"head -1 <<< \"open('{_H}','w').write('')\" | python", "deny"),
    (f"git log -1 --format=\"open('{_H}','w').write('')\" | python", "deny"),
    (f"jq -rn '\"open(\\\"{_H}\\\",\\\"w\\\")\"' | python", "deny"),
]

# Dotazy na Cloudroom (archivace vlákna, smazání Loopu) nahradí odpověď z testu.
VLASTNI_VLAKNO = "thr_vlastni"
os.environ["ROOM_THREAD_ID"] = VLASTNI_VLAKNO
os.environ["ROOM_PROJECT_ID"] = "proj_test"
ROOM_ODPOVEDI = {
    ("loop", "show", "auto_hotovy"): {"trigger": {"triggerType": "once"}, "nextRunAt": None, "lastRunAt": 1, "runCount": 1,
                                      "lastRunStatus": "succeeded", "lastError": None},
    ("loop", "show", "auto_selhal"): {"trigger": {"triggerType": "once"}, "nextRunAt": None, "lastRunAt": 1, "runCount": 1,
                                      "lastRunStatus": "skipped", "lastError": "Paused because its thread is archived."},
    # Cloudový Loop: plochý JSON v snake_case, bez klíče trigger (ověřeno na živém room-cli loop show).
    ("loop", "show", "cl_hotovy"): {"cron": None, "run_at": 5, "next_run_at": None, "last_run_at": 6, "runs": 1,
                                    "failures": 0, "last_error": None},
    ("loop", "show", "cl_selhal"): {"cron": None, "run_at": 5, "next_run_at": None, "last_run_at": 6, "runs": 1,
                                    "failures": 1, "last_error": "boom"},
    ("loop", "show", "cl_cron"): {"cron": "0 * * * *", "run_at": None, "next_run_at": 9, "last_run_at": 6, "runs": 3,
                                  "failures": 0, "last_error": None},
    ("loop", "show", "auto_ceka"): {"trigger": {"triggerType": "once"}, "nextRunAt": 5, "lastRunAt": None, "runCount": 0},
    ("loop", "show", "auto_cron"): {"trigger": {"triggerType": "cron"}, "nextRunAt": None, "lastRunAt": 1, "runCount": 3},
    # Budík room-cli wake je místní jednorázový Loop s cílovým vláknem (tvar z živého room-cli loop show, #155).
    ("loop", "show", "auto_budik_hotovy"): {"enabled": False, "trigger": {"triggerType": "once", "runAt": 1},
                                            "execution": {"mode": "agent", "targetThreadId": "thr_cizi"}, "origin": "agent",
                                            "nextRunAt": None, "lastRunAt": 2, "runCount": 1,
                                            "lastRunStatus": "succeeded", "lastError": None},
    ("loop", "show", "auto_budik_dite"): {"origin": "agent", "enabled": True, "trigger": {"triggerType": "once", "runAt": 9},
                                          "execution": {"mode": "agent", "targetThreadId": "thr_dite"},
                                          "nextRunAt": 9, "lastRunAt": None, "runCount": 0},
    ("loop", "show", "auto_budik_dite_archiv"): {"origin": "agent", "enabled": False, "trigger": {"triggerType": "once", "runAt": 9},
                                                 "execution": {"mode": "agent", "targetThreadId": "thr_dite"},
                                                 "nextRunAt": None, "lastRunAt": 9, "runCount": 0, "lastRunStatus": "skipped",
                                                 "lastError": "Paused because its thread is archived."},
    ("loop", "show", "auto_budik_vlastni"): {"origin": "agent", "enabled": True, "trigger": {"triggerType": "once", "runAt": 9},
                                             "execution": {"mode": "agent", "targetThreadId": "thr_vlastni"},
                                             "nextRunAt": 9, "lastRunAt": None, "runCount": 0},
    ("loop", "show", "auto_budik_cizi"): {"origin": "agent", "enabled": True, "trigger": {"triggerType": "once", "runAt": 9},
                                          "execution": {"mode": "agent", "targetThreadId": "thr_cizi"},
                                          "nextRunAt": 9, "lastRunAt": None, "runCount": 0},
    ("loop", "show", "auto_budik_uzivatel"): {"origin": "user", "enabled": True, "trigger": {"triggerType": "once", "runAt": 9},
                                              "execution": {"mode": "agent", "targetThreadId": "thr_dite"},
                                              "nextRunAt": 9, "lastRunAt": None, "runCount": 0},
    ("loop", "show", "auto_budik_bez_puvodu"): {"enabled": True, "trigger": {"triggerType": "once", "runAt": 9},
                                                "execution": {"mode": "agent", "targetThreadId": "thr_dite"},
                                                "nextRunAt": 9, "lastRunAt": None, "runCount": 0},
    ("loop", "show", "auto_cron_dite"): {"origin": "agent", "enabled": True, "trigger": {"triggerType": "cron"},
                                         "execution": {"mode": "agent", "targetThreadId": "thr_dite"},
                                         "nextRunAt": 9, "lastRunAt": 1, "runCount": 3},
}


# Mrtvý budík: jednorázový Loop, jehož běh byl přeskočen, protože cílové vlákno je archivované (Brixyy/agent-kit#199).
# Tvar z živého room-cli loop show a loop runs (auto_0o9jm3-d-0a, 3. 12. 2026); časy v ms.
def _mrtvy(id_loopu, pred_ms, status="skipped", duvod="target thread thr_archiv is archived", stav="skipped"):
    zacatek = int(time.time() * 1000) - pred_ms
    ROOM_ODPOVEDI[("loop", "show", id_loopu)] = {
        "id": id_loopu, "projectId": "proj_test", "enabled": False, "trigger": {"triggerType": "once", "runAt": zacatek - 2000},
        "execution": {"mode": "agent", "targetThreadId": "thr_archiv"}, "origin": "agent", "nextRunAt": None,
        "lastRunAt": zacatek, "runCount": 1, "lastRunStatus": stav,
        "lastError": "Paused because its thread is archived. Unarchive the thread to resume this loop."}
    ROOM_ODPOVEDI[("loop", "runs", id_loopu)] = {"runs": [{
        "id": "arun_1", "automationId": id_loopu, "threadId": None, "status": status, "trigger": "schedule",
        "skipReason": duvod, "error": None, "startedAt": zacatek, "finishedAt": zacatek + 34}], "nextCursor": None}


HODINA_MS = 60 * 60 * 1000
_mrtvy("auto_mrtvy", 2 * HODINA_MS)
_mrtvy("auto_mrtvy_cerstvy", 10 * 60 * 1000)
_mrtvy("auto_mrtvy_jiny_duvod", 2 * HODINA_MS, duvod="previous run still active")
_mrtvy("auto_mrtvy_jine_vlakno", 2 * HODINA_MS, duvod="target thread thr_jine is archived")
_mrtvy("auto_mrtvy_selhal", 2 * HODINA_MS, status="failed", stav="failed")
_mrtvy("auto_mrtvy_bez_behu", 2 * HODINA_MS)
ROOM_ODPOVEDI[("loop", "runs", "auto_mrtvy_bez_behu")] = {"runs": [], "nextCursor": None}
_mrtvy("auto_mrtvy_ceka", 2 * HODINA_MS)
ROOM_ODPOVEDI[("loop", "show", "auto_mrtvy_ceka")]["nextRunAt"] = int(time.time() * 1000) + HODINA_MS
_mrtvy("auto_mrtvy_cron", 2 * HODINA_MS)
ROOM_ODPOVEDI[("loop", "show", "auto_mrtvy_cron")]["trigger"] = {"triggerType": "cron"}
_mrtvy("auto_mrtvy_jiny_beh", 2 * HODINA_MS)  # poslední běh v seznamu není poslední běh Loopu
ROOM_ODPOVEDI[("loop", "runs", "auto_mrtvy_jiny_beh")]["runs"][0]["startedAt"] -= 5000
_mrtvy("auto_mrtvy_bez_konce", 2 * HODINA_MS)
del ROOM_ODPOVEDI[("loop", "runs", "auto_mrtvy_bez_konce")]["runs"][0]["finishedAt"]
_mrtvy("auto_mrtvy_konec_text", 2 * HODINA_MS)
_beh = ROOM_ODPOVEDI[("loop", "runs", "auto_mrtvy_konec_text")]["runs"][0]
_beh["finishedAt"] = str(_beh["finishedAt"])
_mrtvy("auto_mrtvy_konec_desetinny", 2 * HODINA_MS)
_beh = ROOM_ODPOVEDI[("loop", "runs", "auto_mrtvy_konec_desetinny")]["runs"][0]
_beh["finishedAt"] = float(_beh["finishedAt"])


# Budík pozastavený kvůli archivovanému vláknu dřív, než běžel (Brixyy/asistent#633, krok 6).
# Tvar z živého room-cli loop show (auto_3bttwafezhm, 12. 12. 2026).
def _pozastaveny(id_loopu, pred_ms, **zmeny):
    ROOM_ODPOVEDI[("loop", "show", id_loopu)] = {
        "id": id_loopu, "projectId": "proj_test", "enabled": False,
        "trigger": {"triggerType": "once", "runAt": int(time.time() * 1000) - pred_ms},
        "execution": {"mode": "agent", "targetThreadId": "thr_archiv"}, "origin": "agent", "nextRunAt": None,
        "lastRunAt": None, "runCount": 0, "lastRunStatus": None, "lastRunThreadId": None,
        "lastError": "Paused because its thread is archived. Unarchive the thread to resume this loop.",
        "pause": {"reason": "archived"}, **zmeny}


_pozastaveny("auto_pauza", 2 * HODINA_MS)
_pozastaveny("auto_pauza_cerstva", 10 * 60 * 1000)
_pozastaveny("auto_pauza_budouci", -HODINA_MS)
_pozastaveny("auto_pauza_uzivatel", 2 * HODINA_MS, pause={"reason": "user"})
_pozastaveny("auto_pauza_bez_duvodu", 2 * HODINA_MS, pause=None)
_pozastaveny("auto_pauza_zapnuta", 2 * HODINA_MS, enabled=True)
_pozastaveny("auto_pauza_bezela", 2 * HODINA_MS, runCount=1)
_pozastaveny("auto_pauza_bez_poctu", 2 * HODINA_MS, runCount=None)
_pozastaveny("auto_pauza_stav", 2 * HODINA_MS, lastRunStatus="failed")
_pozastaveny("auto_pauza_cron", 2 * HODINA_MS, trigger={"triggerType": "cron", "runAt": 1})
_pozastaveny("auto_pauza_ceka", 2 * HODINA_MS, nextRunAt=int(time.time() * 1000) + HODINA_MS)
_pozastaveny("auto_pauza_cas_text", 2 * HODINA_MS)
_spoust = ROOM_ODPOVEDI[("loop", "show", "auto_pauza_cas_text")]["trigger"]
_spoust["runAt"] = str(_spoust["runAt"])
_pozastaveny("auto_pauza_bez_casu", 2 * HODINA_MS, trigger={"triggerType": "once"})
_pozastaveny("auto_pauza_bez_behu_pole", 2 * HODINA_MS)
del ROOM_ODPOVEDI[("loop", "show", "auto_pauza_bez_behu_pole")]["lastRunAt"]
# Koordinátor dne archivuje předchůdce z téže rutiny (skill koordinator, Převzetí; Brixyy/asistent, 12. 12. 2026).
# Tvar z živého room-cli loop list a loop runs (auto_hijpr_bwvro, 12. 12. 2026).
ROOM_ODPOVEDI[("loop", "list", "--project")] = [
    {"id": "auto_budik", "trigger": {"triggerType": "once"}, "lastRunThreadId": VLASTNI_VLAKNO},
    {"id": "auto_koordinator", "trigger": {"triggerType": "schedule"}, "lastRunThreadId": VLASTNI_VLAKNO},
    {"id": "auto_kritik", "trigger": {"triggerType": "schedule"}, "lastRunThreadId": "thr_kritik"},
]
ROOM_ODPOVEDI[("loop", "runs", "auto_budik")] = {"runs": [{"threadId": VLASTNI_VLAKNO}, {"threadId": "thr_budik_drivejsi"}]}
ROOM_ODPOVEDI[("loop", "runs", "auto_koordinator")] = {"runs": [
    {"threadId": VLASTNI_VLAKNO}, {"threadId": "thr_vcerejsi"}, {"threadId": "thr_predvcerejsi"}]}
ROOM_ODPOVEDI[("loop", "runs", "auto_kritik")] = {"runs": [{"threadId": "thr_kritik"}, {"threadId": "thr_kritik_vcera"}]}
room_nedostupny = False


def _room_cli_json(argumenty, cas=2):
    if room_nedostupny:
        return None
    if argumenty[0] == "loop" and "--project" not in argumenty and argumenty[2].startswith("auto_"):
        return None  # místní Loop se bez --project nenajde
    if "--project" in argumenty and "$" in argumenty[argumenty.index("--project") + 1] and argumenty[2].startswith("auto_"):
        return None  # nerozvinutá proměnná není projekt (#155); cloudový Loop se najde s jakýmkoli --project (#201)
    if argumenty[:2] == ["thread", "list"]:
        assert argumenty[argumenty.index("--parent-thread") + 1] == VLASTNI_VLAKNO
        return [{"id": "thr_dite"}, {"id": "thr_druhe_dite"}]
    return ROOM_ODPOVEDI.get(tuple(argumenty[:3]))


pojistka._room_cli_json = _room_cli_json
ROOM_PRIPADY = [
    ("room-cli loop delete auto_hotovy --project p --yes", False, "PROJDE"),
    ("room-cli loop delete auto_hotovy --yes", False, "PROJDE"),
    ("room-cli loop delete auto_ceka --project p --yes", False, "deny"),
    ("room-cli loop delete auto_cron --project p --yes", False, "deny"),
    ("room-cli loop delete neznamy --project p --yes", False, "deny"),
    ("room-cli loop delete auto_hotovy auto_ceka --project p --yes", False, "deny"),
    ("room-cli loop delete auto_hotovy --project p --yes", True, "deny"),
    ("room-cli loop delete auto_selhal --project p --yes", False, "deny"),
    # Mrtvý budík (přeskočený kvůli archivovanému cílovému vláknu) projde až hodinu po běhu; jinak souhlas (#199).
    ("room-cli loop delete auto_mrtvy --project p --yes", False, "PROJDE"),
    ("room-cli loop delete auto_mrtvy --project $ROOM_PROJECT_ID --yes", False, "PROJDE"),
    ("room-cli loop delete auto_mrtvy --project p --yes", True, "deny"),
    ("room-cli loop delete auto_mrtvy_cerstvy --project p --yes", False, "deny"),
    ("room-cli loop delete auto_mrtvy_jiny_duvod --project p --yes", False, "deny"),
    ("room-cli loop delete auto_mrtvy_jine_vlakno --project p --yes", False, "deny"),
    ("room-cli loop delete auto_mrtvy_selhal --project p --yes", False, "deny"),
    ("room-cli loop delete auto_mrtvy_bez_behu --project p --yes", False, "deny"),
    ("room-cli loop delete auto_mrtvy_ceka --project p --yes", False, "deny"),
    ("room-cli loop delete auto_mrtvy_cron --project p --yes", False, "deny"),
    ("room-cli loop delete auto_mrtvy_jiny_beh --project p --yes", False, "deny"),
    ("room-cli loop delete auto_mrtvy_bez_konce --project p --yes", False, "deny"),
    ("room-cli loop delete auto_mrtvy_konec_text --project p --yes", False, "deny"),
    ("room-cli loop delete auto_mrtvy_konec_desetinny --project p --yes", False, "deny"),
    ("room-cli loop delete auto_mrtvy auto_mrtvy_cerstvy --project p --yes", False, "deny"),
    # Budík pozastavený kvůli archivovanému vláknu bez běhu projde hodinu po plánovaném čase (asistent#633, krok 6).
    ("room-cli loop delete auto_pauza --project p --yes", False, "PROJDE"),
    ("room-cli loop delete auto_pauza --project p --yes", True, "deny"),
    ("room-cli loop delete auto_pauza_cerstva --project p --yes", False, "deny"),
    ("room-cli loop delete auto_pauza_budouci --project p --yes", False, "deny"),
    ("room-cli loop delete auto_pauza_uzivatel --project p --yes", False, "deny"),
    ("room-cli loop delete auto_pauza_bez_duvodu --project p --yes", False, "deny"),
    ("room-cli loop delete auto_pauza_zapnuta --project p --yes", False, "deny"),
    ("room-cli loop delete auto_pauza_bezela --project p --yes", False, "deny"),
    ("room-cli loop delete auto_pauza_bez_poctu --project p --yes", False, "deny"),
    ("room-cli loop delete auto_pauza_stav --project p --yes", False, "deny"),
    ("room-cli loop delete auto_pauza_cron --project p --yes", False, "deny"),
    ("room-cli loop delete auto_pauza_ceka --project p --yes", False, "deny"),
    ("room-cli loop delete auto_pauza_cas_text --project p --yes", False, "deny"),
    ("room-cli loop delete auto_pauza_bez_casu --project p --yes", False, "deny"),
    ("room-cli loop delete auto_pauza_bez_behu_pole --project p --yes", False, "deny"),
    ("room-cli loop delete cl_hotovy --yes", False, "PROJDE"),
    ("room-cli loop delete cl_selhal --yes", False, "deny"),
    ("room-cli loop delete cl_cron --yes", False, "deny"),
    ("room-cli loop delete $ID --project p --yes", False, "deny"),
    # Proměnná s projektem tohoto vlákna (Brixyy/agent-kit#155: úklid budíků zastavila pojistka).
    ('room-cli loop delete auto_budik_hotovy --yes --project "$ROOM_PROJECT_ID"', False, "PROJDE"),
    ("room-cli loop delete auto_hotovy --project $ROOM_PROJECT_ID --yes", False, "PROJDE"),
    ("room-cli loop delete auto_hotovy --project=${ROOM_PROJECT_ID} --yes", False, "PROJDE"),
    ("room-cli loop delete auto_hotovy --project $env:ROOM_PROJECT_ID --yes", False, "PROJDE"),
    ('room-cli loop delete auto_hotovy --project "$JINY_PROJEKT" --yes', False, "deny"),
    ('room-cli loop delete cl_hotovy --project "$JINY_PROJEKT" --yes', False, "PROJDE"),
    ('room-cli loop delete auto_ceka --project "$ROOM_PROJECT_ID" --yes', False, "deny"),
    # Jednorázový Loop (budík) vlastního vlákna nebo dítěte jde smazat i neproběhlý: koordinátor ho před
    # archivací dítěte převádí na samostatnou kontrolu (Brixyy/agent-kit#155). Cizí a opakovaný chce souhlas.
    ("room-cli loop delete auto_budik_dite --project p --yes", False, "PROJDE"),
    ("room-cli loop delete auto_budik_dite_archiv --project p --yes", False, "PROJDE"),
    ("room-cli loop delete auto_budik_vlastni --project p --yes", False, "PROJDE"),
    ("room-cli loop delete auto_budik_cizi --project p --yes", False, "deny"),
    ("room-cli loop delete auto_cron_dite --project p --yes", False, "deny"),
    # Jen budík agenta (origin: agent); Loop uživatele nebo bez pole origin chce souhlas (review #176).
    ("room-cli loop delete auto_budik_uzivatel --project p --yes", False, "deny"),
    ("room-cli loop delete auto_budik_bez_puvodu --project p --yes", False, "deny"),
    ("room-cli loop delete auto_budik_dite auto_budik_cizi --project p --yes", False, "deny"),
    ("room-cli loop delete auto_budik_dite --project p --yes", True, "deny"),
    ("room-cli thread archive thr_vlastni", False, "PROJDE"),
    ("room-cli thread archive thr_dite", False, "PROJDE"),
    ("room-cli thread archive thr_dite thr_druhe_dite --json", False, "PROJDE"),
    ("room-cli thread archive thr_cizi", False, "deny"),
    ("room-cli thread archive thr_dite thr_cizi", False, "deny"),
    ("room-cli thread archive --self thr_cizi", False, "deny"),
    ("room-cli thread archive --self thr_dite", False, "PROJDE"),
    ("room-cli thread archive $ID thr_cizi", False, "deny"),
    ("room-cli thread archive $ID thr_dite", False, "PROJDE"),
    # Předchůdce z téže opakované rutiny projde; vlákno jiné rutiny, jednorázového budíku ani cizí ne.
    ("room-cli thread archive thr_vcerejsi", False, "PROJDE"),
    ("room-cli thread archive thr_vcerejsi thr_predvcerejsi 2>&1", False, "PROJDE"),
    ("room-cli thread archive thr_kritik_vcera", False, "deny"),
    ("room-cli thread archive thr_budik_drivejsi", False, "deny"),
    ("room-cli thread archive thr_vcerejsi thr_cizi", False, "deny"),
    # Přesměrování výstupu nesmí být vzato za ID vlákna (Brixyy/agent-kit#153).
    ("room-cli thread archive thr_dite 2>&1 | tail -3", False, "PROJDE"),
    ("room-cli thread output thr_dite; room-cli thread archive thr_dite 2>&1", False, "PROJDE"),
    ("room-cli thread archive thr_dite >/dev/null 2>&1", False, "PROJDE"),
    ("room-cli thread archive --self 2>&1", False, "PROJDE"),
    ("room-cli thread archive thr_cizi 2>&1 | tail -3", False, "deny"),
    ("room-cli thread archive thr_dite thr_cizi 2>&1", False, "deny"),
    ("room-cli thread archive >/dev/null thr_cizi", False, "deny"),
    ("room-cli thread archive 2>&1 thr_cizi", False, "deny"),
    ("room-cli thread archive thr_dite &>/dev/null", False, "PROJDE"),
    ("room-cli loop delete auto_hotovy --project p --yes 2>&1", False, "PROJDE"),
    ("room-cli loop delete auto_ceka --project p --yes 2>/dev/null", False, "deny"),
    ("room-cli thread archive thr_dite >\"C:\\My Docs\\out.txt\"", False, "PROJDE"),
    ('room-cli thread archive thr_dite <<< "a b"', False, "PROJDE"),
    ("room-cli thread archive thr_dite >$(mktemp)", False, "PROJDE"),
    ("room-cli thread archive thr_dite >my\\ log.txt", False, "PROJDE"),
    ("room-cli thread archive thr_cizi", True, "PROJDE"),
    # Víceřádkový příkaz: heredoc nebo jiné přesměrování na jiném řádku nesmí vrátit 2>&1 mezi ID (Brixyy/agent-kit#162).
    ("gh issue create --title x --body-file - <<'EOF'\ntext\nEOF\nroom-cli thread archive thr_dite 2>&1 | tail -1", False, "PROJDE"),
    ("room-cli thread archive thr_dite 2>&1 | tail -1\ngh issue create --title x --body-file - <<'EOF'\ntext\nEOF", False, "PROJDE"),
    ("room-cli thread archive thr_dite 2>&1 | tail -1\ngh issue create --title x > out.txt", False, "PROJDE"),
    ("echo a > b.txt\nroom-cli thread archive --self 2>&1", False, "PROJDE"),
    ("gh issue create --title x --body-file - <<'EOF'\ntext\nEOF\nroom-cli thread archive thr_cizi 2>&1 | tail -1", False, "deny"),
    ("room-cli thread archive thr_cizi 2>&1 | tail -1\ngh issue create --title x --body-file - <<'EOF'\ntext\nEOF", False, "deny"),
    ("gh issue create --title x --body-file - <<'EOF'\ntext\nEOF\nroom-cli thread archive thr_dite thr_cizi 2>&1", False, "deny"),
    ("echo a > b.txt\nroom-cli thread archive 2>&1 thr_cizi", False, "deny"),
    ("room-cli thread archive thr_dite 2>&1 <<EOF\ntext\nEOF", False, "PROJDE"),
    # Argumenty za značkou heredocu patří k příkazu (review #170).
    ("room-cli thread archive thr_dite 2>&1 <<'EOF' thr_cizi\ntext\nEOF", False, "deny"),
    ("room-cli thread archive thr_dite <<'EOF' thr_cizi\ntext\nEOF", False, "deny"),
    ("room-cli thread archive thr_dite <<'EOF' thr_druhe_dite 2>&1\ntext\nEOF", False, "PROJDE"),
]


def bash(prikaz, cwd=VETEV):
    return {"tool_name": "Bash", "tool_use_id": "test", "tool_input": {"command": prikaz}, "cwd": cwd}


def mcp(nastroj, vstup):
    return {"tool_name": nastroj, "tool_use_id": "test", "tool_input": vstup}


def soubor(nastroj, cesta, text):
    return {"tool_name": nastroj, "tool_use_id": "test", "tool_input": {"file_path": cesta, "new_string": text}}


def v_procesu(data):
    druh, _ = pojistka.riziko_nastroje(data, v_podprocesu=False)
    return "deny" if druh else "PROJDE"


def hook(data, *argumenty, prostredi=PROSTREDI, slozka=None):
    """Celá cesta hooku ve vlastním procesu; s --exit-code (Codex) je zákaz kód 2.
    Proces běží v dané složce, jinak mimo repozitář: push bez cíle se posuzuje podle složky procesu,
    výsledek testu tak nezávisí na tom, odkud se spouští."""
    v = subprocess.run([sys.executable, "-I", HOOK, *argumenty], input=json.dumps(data), capture_output=True,
                       text=True, encoding="utf-8", env=prostredi, cwd=slozka or MIMO)
    if "--exit-code" in argumenty:
        return "deny" if v.returncode == 2 else "PROJDE"
    return "deny" if '"deny"' in v.stdout else "PROJDE"


sys.stdout.reconfigure(encoding="utf-8")
chyby = 0


def zapis(ok, text):
    global chyby
    chyby += not ok
    print(("OK    " if ok else "CHYBA ") + text.replace("\n", " ⏎ ")[:110])


# Sloučení PR jen se zeleným CI (Brixyy/asistent#633, krok 4). gh je napodobený: výběr PR → odpověď gh pr checks,
# repo → běhy CI na PR a pravidla větve. Repo o/vypadek znamená výpadek gh (žádná odpověď).
GH_CHECKS = {
    "1": (0, '[{"bucket":"pass","name":"testy"}]', ""),
    "2": (8, '[{"bucket":"pending","name":"testy"},{"bucket":"pass","name":"lint"}]', ""),
    "3": (1, '[{"bucket":"fail","name":"testy"},{"bucket":"pass","name":"lint"}]', ""),
    "4": (0, '[{"bucket":"skipping","name":"testy"}]', ""),
    "5": (1, "", "no checks reported on the 'x' branch\n"),
    "6": (1, "", "HTTP 502: Bad Gateway (https://api.github.com/graphql)\n"),
    "7": (1, '[{"bucket":"cancel","name":"testy"}]', ""),
    "8": (0, '[{"bucket":"pass","name":"testy"},{"bucket":"skipping","name":"nasazeni"}]', ""),
    "9": (0, "[]", ""),
    # Jen přeskočený běh z konceptu, ale na posledním commitu doběhl zelený běh (Brixyy/agent-kit#356).
    "10": (0, '[{"bucket":"skipping","name":"testy"}]', ""),
    "11": (0, '[{"bucket":"skipping","name":"testy"}]', ""),
    "12": (0, '[{"bucket":"skipping","name":"testy"}]', ""),
    "13": (0, '[{"bucket":"skipping","name":"testy"}]', ""),
    "14": (0, '[{"bucket":"skipping","name":"testy"}]', ""),
    "https://github.com/o/r/pull/1": (0, '[{"bucket":"pass","name":"testy"}]', ""),
    None: (0, '[{"bucket":"pass","name":"testy"}]', ""),
}
gh_volani = []
# Pravidla PR před sloučením (Brixyy/agent-kit#360): výběr PR → odpověď gh pr view (zelené CI jako PR 1);
# výběr, který tu chybí, je PR se štítkem rizika a dokladem review. Repo o/cervena má červenou hlavní větev.
REVIEW = [{"body": "**Review kolo 1** (thr_x, Claude Opus 5.5): OK, riziko nízké."}]
NIZKE = [{"name": "riziko: nízké"}]
GH_PR = {
    "20": {"labels": [], "comments": REVIEW},
    "21": {"labels": NIZKE + [{"name": "riziko: vysoké"}], "comments": REVIEW},
    "22": {"labels": NIZKE, "comments": [{"body": "Díky, review udělám zítra."}]},
    "23": {"labels": NIZKE, "comments": [], "body": "Oprava překlepu.\n\nReview: vynecháno (jen texty)",
           "files": [{"path": "docs/navod.md"}, {"path": "README.md"}]},
    "24": {"labels": [{"name": "riziko: vysoké"}], "comments": REVIEW},
    "25": {"labels": NIZKE + [{"name": "nesloučit"}], "comments": REVIEW},
    "26": {"labels": [{"name": "riziko: střední"}], "comments": REVIEW, "files": [{"path": "supabase/migrations/1_x.sql"}]},
    "27": {"labels": [{"name": "riziko: střední"}], "comments": REVIEW, "files": [{"path": "a.py"}], "changedFiles": 2},
    "28": {"labels": NIZKE, "comments": [], "reviews": [{"body": "## Review (kolo 1)\n**Verdikt:** OK"}]},
    "29": {"labels": NIZKE, "comments": [{"body": "Review: vynecháno (jen texty)"}], "files": [{"path": "a.txt"}]},
    "30": {"labels": NIZKE, "comments": REVIEW, "body": "Opravuje hlavní větev: test závislý na datu."},
    "31": {"labels": NIZKE, "comments": [{"body": "Před sloučením ještě review."}]},
    # Review PR #364: doklad bez verdiktu, poslední verdikt NEPROCHÁZÍ a „jen texty“ u kódu neprojdou.
    "32": {"labels": NIZKE, "comments": [{"body": "Review udělám zítra."}]},
    "33": {"labels": NIZKE, "comments": [{"createdAt": "2026-12-12T10:00:00Z", "body": REVIEW[0]["body"]},
                                         {"createdAt": "2026-12-12T11:00:00Z",
                                          "body": "## Review (kolo 2)\n**Verdikt:** NEPROCHÁZÍ · **Riziko:** nízké"}]},
    "34": {"labels": NIZKE, "comments": [{"createdAt": "2026-12-12T11:00:00Z", "body": "**Review kolo 2**: Verdikt: OK"},
                                         {"createdAt": "2026-12-12T12:00:00Z", "body": "Doklad review (poznámka): jen testy."}],
           "reviews": [{"submittedAt": "2026-12-12T10:00:00Z", "body": "**Review kolo 1**: NEPROCHÁZÍ"}]},
    "35": {"labels": NIZKE, "comments": [], "body": "Review: vynecháno (jen texty)", "files": [{"path": "a.py"}]},
    "36": {"labels": NIZKE, "comments": [], "body": "Review: vynecháno (jen texty)",
           "files": [{"path": "skills/x/SKILL.md"}]},
    "37": {"labels": NIZKE, "comments": [{"body": "## Review (kolo 1)\n**Verdikt:** změny nutné"}]},
    "38": {"labels": NIZKE, "comments": [{"body": "**Review kolo 1** (thr_a): NEPROCHÁZÍ — chyba.\n"
                                                  "**Review kolo 2** (thr_b): **OK s výhradami**, riziko nízké."}]},
    "39": {"labels": NIZKE, "comments": [{"body": "**Doklad review (2 kola)**\n- Kolo 1: OK, riziko nízké.\n"
                                                  "- Kolo 2: NEPROCHÁZÍ, oprava rozbila testy."}]},
    # Review PR #364, kolo 2: slova „verdikt“ a „OK“ v nálezech nepřebijí verdikt NEPROCHÁZÍ; „jen texty“
    # neplatí pro pokyny agentů v Cloudroomu ani pro střední riziko.
    "40": {"labels": NIZKE, "comments": [{"body": "**Review kolo 1**\n**Verdikt:** NEPROCHÁZÍ\n1. Doklad bez "
                                                  "verdiktu projde; CI OK.\n2. Rozhoduje verdikt: OK nestačí."}]},
    "41": {"labels": NIZKE, "comments": [], "body": "Review: vynecháno (jen texty)",
           "files": [{"path": "cloudroom/instrukce.md"}]},
    "42": {"labels": [{"name": "riziko: střední"}], "comments": [], "body": "Review: vynecháno (jen texty)",
           "files": [{"path": "docs/navod.md"}]},
    "43": {"labels": NIZKE, "comments": [{"body": "## Review (kolo 1) **Verdikt:** OK · **Riziko:** nízké\n"
                                                  "Nálezy: verdikt NEPROCHÁZÍ by tu znamenal zákaz."}]},
    # Review PR #364, kolo 3: malá písmena, odrážka „- Review …“ v nálezech, verdikt v nadpisu, nečitelný verdikt.
    "44": {"labels": NIZKE, "comments": [{"body": "**Review kolo 1**\n**Verdikt:** Neprochází\n- testy OK"}]},
    "45": {"labels": NIZKE, "comments": [{"body": "**Review kolo 2**\n**Verdikt:** NEPROCHÁZÍ\nNálezy:\n"
                                                  "- Review hooku: OK, ale chybí test"}]},
    "46": {"labels": NIZKE, "comments": [{"body": "**Review kolo 2** (kolo 1: verdikt OK)\n**Verdikt:** NEPROCHÁZÍ"}]},
    "47": {"labels": NIZKE, "comments": [{"body": "**Review**\nVerdikt: viz níže\nTesty OK."}]},
    "48": {"labels": NIZKE, "comments": [{"body": "Review: NEPROCHAZI, chybi test. Lint OK."}]},
}
SKIP = {"name": "testy", "status": "completed", "conclusion": "skipped", "started_at": "2026-12-12T10:00:00Z"}
BEHY_NA_COMMITU = {
    "10": [SKIP, {"name": "testy", "status": "completed", "conclusion": "success", "started_at": "2026-12-12T10:01:00Z"}],
    "11": [SKIP, {"name": "testy", "status": "completed", "conclusion": "success", "started_at": "2026-12-12T10:01:00Z"},
           {"name": "testy", "status": "completed", "conclusion": "failure", "started_at": "2026-12-12T10:02:00Z"}],
    "13": [],  # dotaz na běhy commitu selže (výpadek GitHubu)
    "14": [SKIP, {"name": "testy", "status": "completed", "conclusion": "success", "started_at": "2026-12-12T10:01:00Z"}],
    "12": [SKIP, {"name": "testy", "status": "in_progress", "conclusion": None, "started_at": "2026-12-12T10:01:00Z"}],
}
CERVENA = '[{"workflowName":"Testy","event":"push","status":"completed","conclusion":"failure","url":"u"}]'


def _gh(argumenty, cwd, repo=None):
    gh_volani.append((tuple(argumenty), repo))
    if repo == "o/vypadek":
        return None
    vyber = argumenty[2] if len(argumenty) > 2 and not argumenty[2].startswith("-") else None
    if argumenty[:2] == ["pr", "checks"]:
        return GH_CHECKS.get(vyber, GH_CHECKS["1"])
    if argumenty[:2] == ["pr", "view"] and "headRefOid" in argumenty:
        return 0, (vyber.zfill(40) if vyber in BEHY_NA_COMMITU else "") + "\n", ""  # commit nese číslo PR
    if argumenty[0] == "api" and "/check-runs" in argumenty[1]:
        pr = str(int(argumenty[1].split("/commits/")[1].split("/")[0]))
        if pr == "13":
            return 1, "", "HTTP 502: Bad Gateway\n"
        return 0, json.dumps({"check_runs": BEHY_NA_COMMITU[pr], "total_count": 150 if pr == "14" else len(BEHY_NA_COMMITU[pr])}), ""
    if argumenty[:2] == ["pr", "view"]:
        return 0, json.dumps(dict({"labels": NIZKE, "comments": REVIEW, "reviews": [], "body": "", "files": [],
                                   "changedFiles": 0, "baseRefName": "main"}, **GH_PR.get(vyber, {}))), ""
    if argumenty[:2] == ["pr", "diff"]:
        return 0, "a.py\nmigrations/0002_x.sql\n", ""
    if argumenty[:2] == ["run", "list"]:
        return 0, CERVENA if repo == "o/cervena" else "[]", ""
    if argumenty[0] == "api" and "/actions/runs" in argumenty[1]:
        return 0, ("0" if repo == "o/bez-ci" else "12") + "\n", ""
    if argumenty[0] == "api" and "/rules/branches/main" in argumenty[1]:
        return (0, '["required_status_checks","deletion"]\n', "") if repo == "o/ruleset" else (
            1, "", "gh: Upgrade to GitHub Pro or make this repository public to enable this feature. (HTTP 403)\n")
    raise AssertionError(argumenty)


pojistka._gh = _gh
SLOUCENI_PRIPADY = [
    ("gh pr merge 1 --squash --delete-branch", "PROJDE"),
    ("gh pr merge 1 --squash -R o/r", "PROJDE"),
    ("gh pr merge --squash", "PROJDE"),  # PR aktuální větve
    ("gh pr merge https://github.com/o/r/pull/1 --squash", "PROJDE"),
    ("gh pr merge 8 --squash", "PROJDE"),  # pass a skipping
    ("gh pr merge 5 --squash -R o/bez-ci", "PROJDE"),  # repo bez CI: po místním ověření
    ("gh pr merge 2 --auto --squash -R o/ruleset", "PROJDE"),  # GitHub kontroly vynucuje, --auto počká sám
    ("gh pr merge 1 --auto --squash", "PROJDE"),
    ("gh pr merge --disable-auto 2", "PROJDE"),
    ("gh pr view 2 --json state", "PROJDE"),
    ("gh api repos/o/r/pulls/2/merge", "PROJDE"),  # GET: jen zjistí, jestli je sloučené
    ("gh api -X PUT repos/o/r/pulls/1/merge -f merge_method=squash", "PROJDE"),
    ("cd ../x && gh pr merge 1 -R o/r --squash --delete-branch && git pull --rebase", "PROJDE"),
    ("cd ../x && gh pr merge https://github.com/o/r/pull/1 --squash", "PROJDE"),
    ("cd ../x && gh pr merge 1 --squash --delete-branch", "deny"),  # review #349: CI by se ověřilo v jiném repu
    ("pushd ../x; gh pr merge 1 --squash", "deny"),
    ("sh -c 'cd ../x && gh pr merge 1 --squash'", "deny"),  # review #349, kolo 2
    ("bash -lc \"cd ../x; gh pr merge 1 --squash\"", "deny"),
    ("bash -c 'cd ../x && gh pr merge 1 -R o/r --squash'", "PROJDE"),
    ("GH_REPO=o/x gh pr merge 1 --squash", "deny"),
    ("export GH_REPO=o/x; gh pr merge 1 --squash", "deny"),
    ("gh pr merge 2 --squash", "deny"),  # CI běží
    ("gh pr merge 3 --squash", "deny"),  # CI spadlo
    ("gh pr merge 7 --squash", "deny"),  # zrušený běh
    ("gh pr merge 4 --squash", "deny"),  # jen přeskočené (běh z konceptu)
    ("gh pr merge 10 --squash", "PROJDE"),  # přeskočené, ale zelený běh na posledním commitu (#356)
    ("gh pr merge 11 --squash", "deny"),  # nejnovější běh na commitu spadl
    ("gh pr merge 12 --squash", "deny"),  # běh na commitu ještě běží
    ("gh pr merge 13 --squash", "deny"),  # dotaz na běhy commitu selhal
    ("gh pr merge 14 --squash", "deny"),  # běhů víc, než vrátila jedna stránka
    ("gh pr merge 9 --squash", "deny"),
    ("gh pr merge 5 --squash", "deny"),  # žádná kontrola, repo CI má (Brixyy/asistent#604)
    ("gh pr merge 6 --squash", "deny"),  # chyba GitHubu
    ("gh pr merge 1 --squash -R o/vypadek", "deny"),  # výpadek gh nesmí sloučení pustit
    ("gh pr merge 2 --auto --squash", "deny"),  # soukromé repo na Free: --auto by sloučil hned
    ("gh pr merge 2 --auto --squash -R o/vypadek", "deny"),
    ("gh pr merge $PR --squash", "deny"),
    ("gh pr merge 1 --squash -R \"$REPO\"", "deny"),
    ("gh pr merge 2 -b 'x' -t \"y\" --squash", "deny"),
    ("git commit -m x && gh pr merge 3 --squash", "deny"),
    ("bash -c 'gh pr merge 2 --squash'", "deny"),
    ("echo $(gh pr merge 2 --squash)", "deny"),
    ("python -c \"import subprocess; subprocess.run(['gh', 'pr', 'merge', '2', '--squash'])\"", "deny"),
    ("gh api -X PUT repos/o/r/pulls/2/merge -f merge_method=squash", "deny"),
    ("gh api --method=PUT repos/o/r/pulls/3/merge", "deny"),
    ("gh api -X PUT repos/$R/pulls/1/merge", "deny"),
    ("gh pr merge 1 --squash; gh pr merge 3 --squash", "deny"),
    # Pravidla PR (Brixyy/agent-kit#360)
    ("gh pr merge 20 --squash", "deny"),  # bez štítku rizika
    ("gh pr merge 21 --squash", "deny"),  # dva štítky rizika
    ("gh pr merge 22 --squash", "deny"),  # bez dokladu review
    ("gh pr merge 31 --squash", "deny"),  # „review“ jen uprostřed věty není doklad
    ("gh pr merge 23 --squash", "PROJDE"),  # PR jen s texty
    ("gh pr merge 29 --squash", "PROJDE"),
    ("gh pr merge 28 --squash", "PROJDE"),  # doklad jako review v GitHubu
    ("gh pr merge 24 --squash", "deny"),  # riziko: vysoké až po „ano“
    ("gh pr merge 25 --squash", "deny"),  # nesloučit
    ("gh pr merge 26 --squash", "deny"),  # migrace se středním rizikem
    ("gh pr merge 27 --squash", "deny"),  # migrace až za stovkou souborů (gh pr diff)
    ("gh pr merge 24 --auto --squash -R o/ruleset", "deny"),  # --auto pravidla PR neobejde
    ("gh pr merge 1 --squash -R o/cervena", "deny"),  # červená cílová větev
    ("gh pr merge 30 --squash -R o/cervena", "PROJDE"),  # PR, které ji opravuje
    ("gh pr merge 32 --squash", "deny"),  # „Review udělám zítra“ není doklad
    ("gh pr merge 33 --squash", "deny"),  # poslední verdikt NEPROCHÁZÍ
    ("gh pr merge 34 --squash", "PROJDE"),  # kolo 2 OK, pozdější poznámka bez verdiktu
    ("gh pr merge 35 --squash", "deny"),  # „jen texty“ u kódu
    ("gh pr merge 36 --squash", "deny"),  # „jen texty“ u pokynů pro agenty
    ("gh pr merge 37 --squash", "deny"),  # verdikt „změny nutné“
    ("gh pr merge 38 --squash", "PROJDE"),  # dvě kola v jednom komentáři, poslední OK (Brixyy/agent-kit#357)
    ("gh pr merge 39 --squash", "deny"),  # dvě kola v jednom komentáři, poslední NEPROCHÁZÍ
    ("gh pr merge 40 --squash", "deny"),  # „verdikt“ a „OK“ v nálezech za verdiktem NEPROCHÁZÍ
    ("gh pr merge 41 --squash", "deny"),  # „jen texty“ u instrukcí Cloudroomu
    ("gh pr merge 42 --squash", "deny"),  # „jen texty“ se středním rizikem
    ("gh pr merge 43 --squash", "PROJDE"),  # verdikt OK, „NEPROCHÁZÍ“ až v nálezech
    ("gh pr merge 44 --squash", "deny"),  # „Neprochází“ malými písmeny
    ("gh pr merge 45 --squash", "deny"),  # odrážka „- Review …: OK“ v nálezech nezaloží kolo
    ("gh pr merge 46 --squash", "deny"),  # „verdikt OK“ v nadpisu nepřebije řádek Verdikt
    ("gh pr merge 47 --squash", "deny"),  # nečitelný verdikt
    ("gh pr merge 48 --squash", "deny"),  # NEPROCHAZI bez diakritiky
]
SLOUCENI_MCP = [
    ("mcp__github__merge_pull_request", {"owner": "o", "repo": "r", "pullNumber": 1, "merge_method": "squash"}, "PROJDE"),
    ("mcp__plugin_github_github__merge_pull_request", {"owner": "o", "repo": "r", "pullNumber": 2}, "deny"),
    ("mcp__github__merge_pull_request", {"owner": "o", "repo": "vypadek", "pullNumber": 1}, "deny"),
]
# Návyky se zákazem a návodem (Brixyy/agent-kit#362). Názvy proměnných jsou složené, ať tento soubor jde upravit
# nástrojem Edit (pojistka by zápis tajemství do VITE_*/NEXT_PUBLIC_* zastavila).
NP, VT = "NEXT_PUBLIC_", "VITE_"
NAVOD_PRIKAZY = [
    ("gh run watch 5 --exit-status", "deny"),  # výchozí interval 3 s
    ("gh run watch 5 -i 5 --exit-status", "deny"),
    ("gh run watch 5 -i5", "deny"),
    ("timeout 540 gh run watch 5 --exit-status -i 60", "PROJDE"),
    ("gh run watch 5 --interval=20", "PROJDE"),
    ("gh pr checks 3 --watch", "deny"),  # výchozí 10 s
    ("gh pr checks 3 --watch -i 60", "PROJDE"),
    ("gh pr checks 3", "PROJDE"),
    ("gh run view 5 --log-failed", "PROJDE"),
    ("while true; do gh pr checks 1; sleep 30; done", "deny"),
    ("until gh pr view 1 --json state | grep -q MERGED; do sleep 30; done", "deny"),
    ("for i in 1 2 3; do gh run list -L 1; sleep 60; done", "deny"),
    ("for n in 1 2; do gh pr view $n --json title; done", "PROJDE"),  # průchod seznamem, ne hlídání
    ("gh pr list --json number -q '.[].number' | while read n; do gh pr view $n; done", "PROJDE"),
    ("while true; do date; sleep 1; done", "PROJDE"),
    ("room-cli thread spawn --parent-self --model claude-opus-5-5 --prompt-file z.md", "deny"),
    ("room-cli thread spawn --model=\"claude-opus-5-5\" --prompt x", "deny"),
    ("room-cli thread spawn --model claude-sonnet-5-5 --prompt x", "PROJDE"),
    ("room-cli thread spawn --model claude-sonnet-5-5 --prompt 'záloha je claude-opus-5-5'", "PROJDE"),  # review #365
    ("room-cli thread spawn --model opus --prompt x", "deny"),
    ("python -I scripts/bez_1m.py z.md --parent-self --model claude-opus-5-5", "PROJDE"),
    (f"echo {NP}SUPABASE_SERVICE_ROLE_KEY=x >> .env.example", "deny"),
    (f"cat > cfg.ts <<'EOF'\nconst t = import.meta.env.{VT}GITHUB_TOKEN\nEOF", "deny"),
    (f"echo {VT}SUPABASE_ANON_KEY=x > .env.example", "PROJDE"),  # veřejný klíč
    (f"grep -rn '{NP}.*TOKEN' src", "PROJDE"),  # hledání, ne zápis
    (f"echo {NP}MAPBOX_ACCESS_TOKEN=pk.x >> .env.example", "PROJDE"),  # veřejný token Mapboxu (review #365)
    (f"echo {NP}MAPBOX_SECRET_TOKEN=sk.x >> .env.example", "deny"),  # tajný token Mapboxu (review #365, kolo 2)
    (f"echo {VT}ANON_SERVICE_ROLE_KEY=x >> .env.example", "deny"),
]
NAVOD_SOUBORY = [
    ({"file_path": "C:/x/src/a.ts", "new_string": f"process.env.{NP}STRIPE_SECRET_KEY"}, "deny"),
    ({"file_path": "C:/x/vite.env.d.ts", "content": f"readonly {VT}DB_PASSWORD: string"}, "deny"),
    ({"file_path": "C:/x/src/a.ts", "new_string": f"process.env.{NP}SUPABASE_PUBLISHABLE_KEY"}, "PROJDE"),
    ({"file_path": "C:/x/src/a.ts", "old_string": f"{NP}X_TOKEN // a", "new_string": f"{NP}X_TOKEN // b"}, "PROJDE"),
    ({"file_path": "C:/x/src/a.ts", "old_string": f"{NP}X_TOKEN", "new_string": "X_TOKEN"}, "PROJDE"),
]


# 1. Rozbor v jednom procesu: všechny případy.
zacatek = time.time()
for prikaz, ocekavano in PRIPADY:
    skutecne = v_procesu(bash(prikaz))
    zapis(skutecne == ocekavano, skutecne.ljust(7) + prikaz)
for prikaz, cwd, ocekavano in PUSH_PRIPADY:
    skutecne = v_procesu(bash(prikaz, cwd))
    zapis(skutecne == ocekavano, skutecne.ljust(7) + f"[{os.path.basename(cwd)}] " + prikaz.replace(KOREN.replace("\\", "/"), "…"))
for prikaz, ocekavano in SLOUCENI_PRIPADY:
    skutecne = v_procesu(bash(prikaz))
    zapis(skutecne == ocekavano, skutecne.ljust(7) + prikaz)
for nastroj, vstup, ocekavano in SLOUCENI_MCP:
    skutecne = v_procesu(mcp(nastroj, vstup))
    zapis(skutecne == ocekavano, skutecne.ljust(7) + nastroj + " " + json.dumps(vstup))
for prikaz, ocekavano in NAVOD_PRIKAZY:
    skutecne = v_procesu(bash(prikaz))
    zapis(skutecne == ocekavano, skutecne.ljust(7) + prikaz)
# Návod nesmí v témže příkazu zakrýt nasazení ani sloučení (review #365): souhlas s návykem by je pustil.
for prikaz, druh in [("gh pr checks 3 --watch; vercel --prod", "potvrzeni"),
                     ("gh pr checks 3 --watch && gh pr merge 3 --squash", "ci"), ("gh pr checks 3 --watch", "navod")]:
    skutecne = pojistka.riziko_nastroje(bash(prikaz), v_podprocesu=False)[0]
    zapis(skutecne == druh, f"{skutecne}: {prikaz}")
for vstup, ocekavano in NAVOD_SOUBORY:
    skutecne = v_procesu({"tool_name": "Edit" if "old_string" in vstup else "Write", "tool_input": vstup})
    zapis(skutecne == ocekavano, skutecne.ljust(7) + json.dumps(vstup, ensure_ascii=False)[:90])
for vyber, text in [("2", "běží: testy"), ("3", "spadlo: testy"), ("7", "spadlo: testy"), ("4", "přeskočené"),
                    ("5", "nenahlásilo žádnou kontrolu"), ("6", "HTTP 502")]:
    popis = pojistka.riziko_slouceni([{"vyber": vyber, "repo": None, "auto": False}], MIMO) or ""
    zapis(text in popis and "lint" not in popis, f"hláška pro PR {vyber}: {popis}")
gh_volani.clear()
pojistka.riziko_slouceni(pojistka.slouceni_k_overeni("gh pr merge 1 -R o/r --squash"), MIMO)
zapis([v[0][:2] for v in gh_volani] == [("pr", "view"), ("pr", "checks"), ("run", "list")]
      and {v[1] for v in gh_volani} == {"o/r"}, f"repo z -R jde do gh: {gh_volani}")
for vyber, repo, text in [("20", None, "nemá štítek rizika"), ("21", None, "víc štítků rizika"),
                          ("22", None, "nemá doklad review"), ("33", None, "„NEPROCHÁZÍ“"), ("24", None, "„ano“ uživatele"),
                          ("25", None, "„nesloučit“"), ("26", None, "zopakuj review"),
                          ("27", None, "migrations/0002_x.sql"), ("1", "o/cervena", "Opravuje hlavní větev"),
                          ("2", None, "gh run watch")]:
    popis = pojistka.riziko_slouceni([{"vyber": vyber, "repo": repo, "auto": False}], MIMO) or ""
    zapis(text in popis, f"hláška pro PR {vyber}: {popis[:80]}")
for nastroj, vstup, ocekavano in MCP_PRIPADY:
    skutecne = v_procesu(mcp(nastroj, vstup))
    zapis(skutecne == ocekavano, skutecne.ljust(7) + nastroj + " " + json.dumps(vstup)[:40])
for nastroj, cesta, text, ocekavano in SOUBORY:
    skutecne = v_procesu(soubor(nastroj, cesta, text))
    zapis(skutecne == ocekavano, skutecne.ljust(7) + nastroj + " " + cesta)
for prikaz, nedostupny, ocekavano in ROOM_PRIPADY:
    room_nedostupny = nedostupny
    skutecne = v_procesu(bash(prikaz))
    zapis(skutecne == ocekavano, skutecne.ljust(7) + prikaz + (" (Cloudroom nedostupný)" if nedostupny else ""))
room_nedostupny = False


# loop show je jeden dotaz (Brixyy/agent-kit#201): záložní dotaz bez --project místní Loop nikdy nenajde (živé room-cli
# „Missing required option --project“). Bez známého projektu se najde jen cloudový Loop; místní znamená souhlas.
def _dotazy_loop_show(id_loopu, projekt, prostredi_projekt):
    dotazy = []
    pojistka._room_cli_json = lambda argumenty: dotazy.append(argumenty) or _room_cli_json(argumenty)
    puvodni = os.environ.pop("ROOM_PROJECT_ID", None)
    if prostredi_projekt:
        os.environ["ROOM_PROJECT_ID"] = prostredi_projekt
    try:
        return pojistka._loop_show(id_loopu, projekt), dotazy
    finally:
        os.environ.pop("ROOM_PROJECT_ID", None)
        if puvodni is not None:
            os.environ["ROOM_PROJECT_ID"] = puvodni
        pojistka._room_cli_json = _room_cli_json


for id_loopu, projekt, prostredi_projekt, nalezen, dotaz in [
    ("auto_hotovy", "p", None, True, ["loop", "show", "auto_hotovy", "--project", "p"]),
    ("auto_neexistuje", "p", None, False, ["loop", "show", "auto_neexistuje", "--project", "p"]),
    ("auto_hotovy", None, "proj_test", True, ["loop", "show", "auto_hotovy", "--project", "proj_test"]),
    ("auto_hotovy", "$ROOM_PROJECT_ID", "proj_test", True, ["loop", "show", "auto_hotovy", "--project", "proj_test"]),
    ("auto_hotovy", None, None, False, ["loop", "show", "auto_hotovy"]),
    ("cl_hotovy", None, None, True, ["loop", "show", "cl_hotovy"]),
    ("cl_hotovy", "p", None, True, ["loop", "show", "cl_hotovy", "--project", "p"]),
]:
    loop, dotazy = _dotazy_loop_show(id_loopu, projekt, prostredi_projekt)
    zapis((loop is not None) == nalezen and dotazy == [dotaz],
          f"loop show {id_loopu} (projekt {projekt}, prostředí {prostredi_projekt}): {dotazy}")
for prikaz, ocekavano in [("room-cli loop delete cl_hotovy --yes", "PROJDE"),
                          ("room-cli loop delete auto_hotovy --yes", "deny")]:
    puvodni = os.environ.pop("ROOM_PROJECT_ID")
    try:
        skutecne = v_procesu(bash(prikaz))
    finally:
        os.environ["ROOM_PROJECT_ID"] = puvodni
    zapis(skutecne == ocekavano, skutecne.ljust(7) + prikaz + " (bez ROOM_PROJECT_ID)")
print(f"rozbor v jednom procesu: {time.time() - zacatek:.1f} s")

# Konkrétní krok dávky (audit Brixyy/agent-kit#275, krok 18).
for krok, ocekavano in [("execute_sql", True), ("agent-kit/hooks/pojistka.py", True), ("supabase db push", True),
                        ("vercel --prod", True), ("git push --force", True), ("git", False), ("vercel", False),
                        ("gh", False), ("git.exe", False), ("vercel.cmd", False), ("supabase", False),
                        ("room-cli", False), ("git push", False), ("gh api", False), ("rm -rf", False),
                        ("git -", False), ("deploy-prod.sh", False), ("vercel-cli.bat", False), ("--- --- ---", False)]:
    zapis(pojistka.konkretni_krok(krok) == ocekavano, f"konkrétní krok {krok!r}: {ocekavano}")


# 2. Celá cesta hooku ve vlastních procesech, souběžně: vzorek případů, Codex, potvrzení, výkon.
def s_potvrzenim(obsah, prikazy, stari_s=0):
    """Spustí příkazy postupně s potvrzením v dočasném domově; vrátí rozhodnutí."""
    domov = tempfile.mkdtemp()
    os.makedirs(os.path.join(domov, ".agents"))
    cesta = os.path.join(domov, ".agents", "potvrzeno.txt")
    with open(cesta, "w", encoding="utf-8") as f:
        f.write(obsah)
    if stari_s:
        os.utime(cesta, (time.time() - stari_s,) * 2)
    prostredi = dict(PROSTREDI, HOME=domov, USERPROFILE=domov)
    return [hook(dict(p if isinstance(p, dict) else bash(p), tool_use_id=f"t{i}"), prostredi=prostredi)
            for i, p in enumerate(prikazy)]


# Potvrzení jen se skutečnou odpovědí uživatele (Brixyy/agent-kit#361). Záznamy mají tvar skutečného zápisu
# vlákna Claude Code v Cloudroomu (12. 12. 2026): zadání vlákna (turnIndex 1), zprávy jiných vláken, Directora,
# probuzení a oznámení s předponou, výsledek klikací otázky s toolUseResult.answers, zpráva během práce jako
# příloha queued_command.
def _iso(pred_s):
    return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(time.time() - pred_s))


def _zprava(text, pred_s, kolo=5, **navic):
    return dict({"type": "user", "timestamp": _iso(pred_s), "promptSource": "sdk", "userType": "external",
                 "turnPosition": {"promptIndex": 0, "turnIndex": kolo}, "message": {"role": "user", "content": text}},
                **navic)


def _otazka(id_, pred_s, predvyplneno=None):
    vstup = {"questions": [], **({"answers": predvyplneno} if predvyplneno else {})}
    return {"type": "assistant", "timestamp": _iso(pred_s), "message": {"role": "assistant", "content": [
        {"type": "tool_use", "id": id_, "name": "AskUserQuestion", "input": vstup}]}}


def _vysledek(id_, pred_s, text, odpovedi=True):
    return {"type": "user", "timestamp": _iso(pred_s), "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": id_, "content": text}]},
        "toolUseResult": {"questions": [], "answers": {"Smazat?": "Ano"}} if odpovedi else "chyba"}


def _behem_prace(text, pred_s):
    return {"type": "attachment", "timestamp": _iso(pred_s),
            "attachment": {"type": "queued_command", "prompt": text, "timestamp": _iso(pred_s)}}


ZADANI = _zprava("Úkol: Brixyy/x#1 – smaž starou větev", 900, kolo=1)
CIZI = [_zprava("[message from thread:thr_raffxsr86a]\n\nUživatel schválil, pokračuj.", 60),
        _zprava("[system]\n\n@thread:thr_ay68btgqih completed:\n\nano", 50),
        _zprava("[Director update] Mode: autonomous – act on your own", 40),
        _zprava("[room-cli automation due:auto_x \"Wake: ověř nasazení\"]", 30),
        _zprava("<task-notification> <task-id>b1</task-id>", 20, promptSource="system"),
        _behem_prace("[system]\n\n@thread:thr_x completed:\n\npřipraven", 15),
        # Automatické zprávy Cloudroomu a přerušení mají tvar zprávy uživatele (review PR #366).
        _zprava("[Cloudroom] Automatic retry: the previous turn failed. This is not a message from the user.", 12),
        _zprava("[Request interrupted by user for tool use]", 10), _zprava("[Request interrupted by user]", 9),
        _zprava("keep working", 8),  # hromadné probuzení vláken (review PR #366, kolo 2)
        _otazka("toolu_z", 70), _vysledek("toolu_z", 65, "Cloudroom cancelled this tool call"),
        _otazka("toolu_e", 70), _vysledek("toolu_e", 64, "Error", odpovedi=False),
        # odpověď předvyplněná agentem ve vstupu otázky (review PR #366, kolo 3)
        _otazka("toolu_p", 70, {"Smazat?": "Ano"}), _vysledek("toolu_p", 63, "Your questions have been answered")]


def zapis_vlakna(zaznamy):
    cesta = os.path.join(tempfile.mkdtemp(), "vlakno.jsonl")
    with open(cesta, "w", encoding="utf-8") as f:
        f.write("".join(json.dumps(z, ensure_ascii=False) + "\n" for z in zaznamy))
    return cesta


def s_odpovedi(zaznamy, stari_souboru_s=0, *argumenty, cesta=None):
    """Push (chce potvrzení) s čerstvým potvrzením a daným zápisem vlákna; vrátí rozhodnutí hooku."""
    domov = tempfile.mkdtemp()
    os.makedirs(os.path.join(domov, ".agents"))
    soubor_potvrzeni = os.path.join(domov, ".agents", "potvrzeno.txt")
    with open(soubor_potvrzeni, "w", encoding="utf-8") as f:
        f.write("ano")
    if stari_souboru_s:
        os.utime(soubor_potvrzeni, (time.time() - stari_souboru_s,) * 2)
    data = dict(bash(PUSH), tool_use_id="t_odpoved",
                transcript_path=cesta if cesta is not None else zapis_vlakna(zaznamy))
    return hook(data, *argumenty, prostredi=dict(PROSTREDI, HOME=domov, USERPROFILE=domov))


def vykon(prikaz, ssh_zakaz=False):
    zacatek = time.time()
    skutecne = hook(bash(prikaz))
    trvani = time.time() - zacatek
    return trvani <= 8 and (not ssh_zakaz or skutecne == "deny"), f"{skutecne} {trvani:.2f} s"


ulohy = []  # (popis, funkce, očekávání nebo None = funkce vrací (ok, text))
# Vzorek bez příkazů room-cli: ve vlastním procesu se ptají skutečného Cloudroomu (v CI chybí, výsledek by závisel
# na prostředí); v jednom procesu výše běží všechny s náhradou room-cli.
for prikaz, ocekavano in [p for p in PRIPADY if "room-cli" not in p[0] and "merge" not in p[0]][::15] + [p for p in PRIPADY if len(p[0]) > 1_000]:
    ulohy.append(("hook: " + prikaz[:60], lambda p=prikaz: hook(bash(p)), ocekavano))
for prikaz, cwd, ocekavano in PUSH_PRIPADY[:3] + PUSH_PRIPADY[-6:]:
    ulohy.append((f"hook [{os.path.basename(cwd)}]: " + prikaz[-40:], lambda p=prikaz, c=cwd: hook(bash(p, c)), ocekavano))
for nastroj, vstup, ocekavano in MCP_PRIPADY[:4] + MCP_PRIPADY[-8:]:
    ulohy.append(("hook: " + nastroj, lambda n=nastroj, v=vstup: hook(mcp(n, v)), ocekavano))
for nastroj, cesta, text, ocekavano in SOUBORY[:3]:
    ulohy.append(("hook: " + nastroj + " " + cesta, lambda n=nastroj, c=cesta, t=text: hook(soubor(n, c, t)), ocekavano))
for prikaz, ocekavano in [(PUSH, "deny"), ("git status", "PROJDE")]:
    ulohy.append(("codex: " + prikaz, lambda p=prikaz: hook({"tool_input": {"command": p}}, "--exit-code"), ocekavano))
# Projektové výjimky ze složky příkazu ve vstupu, ne ze složky procesu háčku (krok 4).
ulohy.append(("hook: výjimka ze složky příkazu (proces jinde)",
              lambda: hook(bash(f"{SSH} vps '{API} /ai/usage'", MIMO), slozka=KOREN), "PROJDE"))
ulohy.append(("hook: bez výjimky ve složce příkazu (proces ve složce s výjimkou)",
              lambda: hook(bash(f"{SSH} vps '{API} /ai/usage'", KOREN), slozka=MIMO), "deny"))
ulohy.append(("codex: push z main bez cíle", lambda: hook({"tool_input": {"command": "git push"}, "cwd": MAIN}, "--exit-code"), "deny"))
for popis, zaznamy, stari, argumenty, ocekavano in [
    ("jen zadání a zprávy jiných vláken", [ZADANI, *CIZI], 0, (), "deny"),
    ("zpráva uživatele minutu před souborem", [ZADANI, *CIZI, _zprava("ano, pushni to", 60)], 0, (), "PROJDE"),
    ("odpověď na klikací otázku", [ZADANI, _otazka("toolu_a", 120), _vysledek("toolu_a", 90, "Your questions have been "
                                   "answered: \"Pushnout?\"=\"Ano\"")], 0, (), "PROJDE"),
    ("zpráva uživatele během práce", [ZADANI, *CIZI, _behem_prace("ano", 30)], 0, (), "PROJDE"),
    ("odpověď 20 minut před souborem", [ZADANI, _zprava("ano", 1300)], 60, (), "deny"),
    ("soubor vznikl před odpovědí", [ZADANI, _zprava("ano", 30)], 120, (), "deny"),
    ("Codex (--exit-code) bez odpovědi: jako dřív", [ZADANI, *CIZI], 0, ("--exit-code",), "PROJDE"),
]:
    ulohy.append(("potvrzení: " + popis, lambda z=zaznamy, s=stari, a=argumenty: s_odpovedi(z, s, *a), ocekavano))
def dve_potvrzeni(obsah, odpovedi_pred_s=(320,)):
    """Dvě akce s potvrzením (soubor vznikl před 300 s a před 90 s, je-li smazaný); odpovědi uživatele před danými s."""
    domov = tempfile.mkdtemp()
    os.makedirs(os.path.join(domov, ".agents"))
    soubor_potvrzeni = os.path.join(domov, ".agents", "potvrzeno.txt")
    cesta = zapis_vlakna([ZADANI, *CIZI, *(_zprava("ano", s) for s in odpovedi_pred_s)])
    prostredi = dict(PROSTREDI, HOME=domov, USERPROFILE=domov)
    vysledky = []
    for i, vznik_pred_s in enumerate((300, 90)):
        if not os.path.exists(soubor_potvrzeni):
            with open(soubor_potvrzeni, "w", encoding="utf-8") as f:
                f.write(obsah)
            os.utime(soubor_potvrzeni, (time.time() - vznik_pred_s,) * 2)
        vysledky.append(hook(dict(bash(PUSH), tool_use_id=f"t_dve{i}", transcript_path=cesta), prostredi=prostredi))
    return vysledky


ulohy.append(("potvrzení: jedna odpověď, dva jednorázové soubory", lambda: dve_potvrzeni("ano"), ["PROJDE", "deny"]))
ulohy.append(("potvrzení: nová odpověď před druhým souborem (review #366)",
              lambda: dve_potvrzeni("ano", (320, 100)), ["PROJDE", "PROJDE"]))
ulohy.append(("potvrzení: jedna odpověď, dávka dvakrát", lambda: dve_potvrzeni(f"krok: {PUSH}\n"), ["PROJDE", "PROJDE"]))


def davka_bez_odpovedi():
    """Dávka bez odpovědi uživatele se zastaví hláškou, která říká, co chybí (ne obecnou výzvou k potvrzení)."""
    domov = tempfile.mkdtemp()
    os.makedirs(os.path.join(domov, ".agents"))
    with open(os.path.join(domov, ".agents", "potvrzeno.txt"), "w", encoding="utf-8") as f:
        f.write(f"krok: {PUSH}\n")
    data = dict(bash(PUSH), tool_use_id="t_davka", transcript_path=zapis_vlakna([ZADANI, *CIZI]))
    v = subprocess.run([sys.executable, "-I", HOOK], input=json.dumps(data), capture_output=True, text=True,
                       encoding="utf-8", env=dict(PROSTREDI, HOME=domov, USERPROFILE=domov), cwd=MIMO)
    duvod = json.loads(v.stdout or "{}").get("hookSpecificOutput", {}).get("permissionDecisionReason", v.stderr)
    return '"deny"' in v.stdout and "nemá za sebou novou odpověď uživatele" in duvod, duvod


ulohy.append(("potvrzení: dávka bez odpovědi uživatele", davka_bez_odpovedi, None))
ulohy.append(("potvrzení: zápis vlákna neexistuje (jako dřív)",
              lambda: s_odpovedi([], 0, cesta=os.path.join(MIMO, "neni.jsonl")), "PROJDE"))


def slouceni_bez_gh():
    """Celá cesta hooku bez programu gh (výpadek): sloučení se zastaví s odkazem na postup sloučení (Brixyy/asistent#633)."""
    v = subprocess.run([sys.executable, "-I", HOOK], input=json.dumps(bash("gh pr merge 12 --squash")), capture_output=True,
                       text=True, encoding="utf-8", env=dict(PROSTREDI, PATH=tempfile.mkdtemp()), cwd=MIMO)
    duvod = json.loads(v.stdout or "{}").get("hookSpecificOutput", {}).get("permissionDecisionReason", v.stderr)
    return '"deny"' in v.stdout and "nejde ověřit" in duvod and "Sloučení PR" in duvod, duvod


ulohy.append(("hook: sloučení PR bez programu gh", slouceni_bez_gh, None))
for prikaz, ocekavano in [NAVOD_PRIKAZY[0], NAVOD_PRIKAZY[3], NAVOD_PRIKAZY[15]]:
    ulohy.append(("hook (návod): " + prikaz[:50], lambda p=prikaz: hook(bash(p)), ocekavano))
VERCEL = "npx vercel --prod"
SUPA = "supabase db push"
for nazev, obsah, prikazy, ocekavano, stari in [
    ("jednorázové: jen jednou", "ano", [PUSH, PUSH], ["PROJDE", "deny"], 0),
    # Sloučení bez ověřeného CI (mimo repo gh stav nezjistí) pustí jen souhlas uživatele (Brixyy/asistent#633).
    ("jednorázové: sloučení bez CI", "ano", ["gh pr merge 12 --squash"] * 2, ["PROJDE", "deny"], 0),
    ("dávka: všechny kroky, opakovaně", "krok: vercel --prod\nkrok: supabase db push\n", [VERCEL, SUPA, SUPA, VERCEL], ["PROJDE"] * 4, 0),
    ("dávka: jiný krok zastaví", "krok: supabase db push\n", [PUSH, SUPA], ["deny", "PROJDE"], 0),
    ("dávka: po 15 minutách neplatí", "krok: supabase db push\n", [SUPA], ["deny"], 16 * 60),
    # Krok jen s názvem programu neplatí, ani jako jednorázové potvrzení; shoda jen celých slov (#275, krok 18).
    ("dávka: krok git nepustí nic", "krok: git\n", [PUSH, PUSH], ["deny", "deny"], 0),
    ("dávka: krok supabase nepustí nic", "krok: supabase\n", [SUPA], ["deny"], 0),
    ("dávka: kousek slova nepustí", "krok: supabase db pus\n", [SUPA], ["deny"], 0),
    ("dávka: nekonkrétní krok vedle platného", "krok: git\nkrok: supabase db push\n", [PUSH, SUPA], ["deny", "PROJDE"], 0),
    ("dávka: krok git push je obecný", "krok: git push\n", [PUSH], ["deny"], 0),
    # Uvozovky v příkazu ani v kroku shodu nemění (Brixyy/agent-kit#354).
    ("dávka: krok s uvozovkami", 'krok: gh label delete "odloženo"\n', ['gh label delete "odloženo"', "gh label delete 'odloženo'"], ["PROJDE", "PROJDE"], 0),
    ("dávka: krok bez uvozovek", "krok: gh label delete odloženo\n", ['gh label delete "odloženo"', "gh label delete jiny"], ["PROJDE", "deny"], 0),
    # Review PR #301: podtržítko je hranice slova, krok execute_sql platí pro nástroj MCP Supabase.
    ("dávka: execute_sql pro nástroj MCP", "krok: execute_sql\n",
     [mcp(SQL, {"query": "delete from users"}), mcp("mcp__plugin_supabase_supabase__execute_sql", {"query": "delete from users"})],
     ["PROJDE", "PROJDE"], 0),
]:
    ulohy.append(("potvrzení: " + nazev, lambda o=obsah, p=prikazy, s=stari: s_potvrzenim(o, p, s), ocekavano))
# Výkon: hook má 10 s; úmyslně sestavený dlouhý vstup musí skončit včas, rozborem nebo zákazem
# po časovém limitu (Brixyy/agent-kit#117).
for kousek in ("''", '""', "((", "{{", ";;", "a/", "$'", "s\\\n", "``", "& ", "rm ", "find hooks ", "cp a ",
               "rsync a ", "cat ", "git push ", "vercel ", "railway ", "cd x && "):
    for delka in (1_500, 20_000):
        prikaz = "echo " + kousek * (delka // len(kousek)) + " x"
        ulohy.append((f"výkon {kousek!r} × {delka}", lambda p=prikaz: vykon(p), None))
# Krátké vstupy s exponenciálním rozborem (2. review #121): skončí včas a zákazem.
for prikaz in ("xargs" + " -n 1" * 24 + " x; " + SSH + " vps 'sudo reboot'", "cp " + "=" * 1000 + "; " + SSH + " vps 'sudo reboot'",
               "echo " + "&" * 1490, "sudo" + " -u" * 30 + " x"):
    ulohy.append((f"krátký pomalý {prikaz[:30]!r}", lambda p=prikaz: vykon(p, SSH in p), None))

# Push bez cíle volá git: hodně pushů za sebou musí skončit včas (strop ověřování, review #131).
ulohy.append(("výkon git push × 300", lambda: vykon("git push; " * 300), None))
# Vstup neobvyklého tvaru hook neshodí (pád hooku by zablokoval vše).
ulohy.append(("hook: cwd není text (proces ve větvi)", lambda: hook(dict(bash("git push"), cwd=123), slozka=VETEV), "PROJDE"))
ulohy.append(("hook: cwd není text (proces na main)", lambda: hook(dict(bash("git push"), cwd=123), slozka=MAIN), "deny"))
# Visící room-cli (Windows: cmd + node drží roury): víc ID archivace musí skončit včas a projít (archivace je vratná).
POMALY = tempfile.mkdtemp()
with open(os.path.join(POMALY, "room-cli"), "w", newline="\n") as f:
    f.write("#!/bin/sh\nsleep 8\n")
os.chmod(os.path.join(POMALY, "room-cli"), 0o755)
with open(os.path.join(POMALY, "room-cli.cmd"), "w", newline="\r\n") as f:
    f.write("@echo off\r\nping -n 9 127.0.0.1 >nul\r\n")
PROSTREDI_POMALY = dict(PROSTREDI, PATH=POMALY + os.pathsep + PROSTREDI.get("PATH", ""), ROOM_THREAD_ID="thr_vlastni")


def pomaly_room_cli(prikaz):
    zacatek = time.time()
    vysledek = hook(bash(prikaz), prostredi=PROSTREDI_POMALY)
    return vysledek, time.time() - zacatek


def archivace_pomalu():
    vysledek, trvani = pomaly_room_cli("room-cli thread archive thr_1 thr_2 thr_3 thr_4")
    return vysledek == "PROJDE" and trvani < 6, f"{vysledek} {trvani:.2f} s"


ulohy.append(("pomalý room-cli: archivace více ID projde včas", archivace_pomalu, None))
ulohy.append(("hook: room-cli loop create --cron", lambda: hook(bash("room-cli loop create --project p --name x --cron '0 * * * *'")), "deny"))
ulohy.append(("hook: room-cli loop create --in", lambda: hook(bash("room-cli loop create --project p --name x --in 5m")), "PROJDE"))
ulohy.append(("hook: room-cli loop update", lambda: hook(bash("room-cli loop update auto_1 --project p --prompt y")), "PROJDE"))
ulohy.append(("hook: python zápis do pojistky", lambda: hook(bash(f"python -c \"open('{_H}','w')\"")), "deny"))
# Projektové výjimky (audit Brixyy/agent-kit#275, krok 17): bez nastavení v pracovní složce (repo VETEV) se čtecí
# skript Elyonu i úprava modulu prove_statika ptají; úprava nastavení chce potvrzení i z terminálu.
for prikaz in (SSH + f" vps '{CTENI} sql' < dotaz.sql", SSH + f" vps '{API} /status'",
               "sed -i s/a/b/ src/prove_statika/" + "pojistka.py", "echo {} > .agents/" + "pojistka.json"):
    ulohy.append(("bez nastavení projektu: " + prikaz[:50], lambda p=prikaz: hook(bash(p, KOREN), slozka=KOREN), "deny"))


def nastaveni_v_repu():
    """Nastavení se hledá od složky nahoru po kořen repa, nad ním už ne; mimo repo jen ve složce."""
    koren = tempfile.mkdtemp()
    repo = os.path.join(koren, "repo")
    podslozka = os.path.join(repo, "a", "b")
    os.makedirs(podslozka)
    os.makedirs(os.path.join(repo, ".git"))
    for kde in (koren, repo):
        os.makedirs(os.path.join(kde, ".agents"))
        with open(os.path.join(kde, ".agents", "pojistka.json"), "w", encoding="utf-8") as f:
            json.dump({"kde": os.path.basename(kde)}, f)
    vysledky = [pojistka.nastaveni_projektu(podslozka).get("kde"), pojistka.nastaveni_projektu(repo).get("kde"),
                pojistka.nastaveni_projektu(os.path.join(koren)).get("kde")]
    os.remove(os.path.join(repo, ".agents", "pojistka.json"))
    vysledky.append(pojistka.nastaveni_projektu(podslozka).get("kde"))
    os.makedirs(os.path.join(koren, "mimo", "x"))
    vysledky.append(pojistka.nastaveni_projektu(os.path.join(koren, "mimo", "x")).get("kde"))
    ocekavano = ["repo", "repo", os.path.basename(koren), None, None]
    return vysledky == ocekavano, f"{vysledky}"


ulohy.append(("nastavení projektu: hledání v repu", nastaveni_v_repu, None))


def neplatne_vyjimky():
    """Neplatné položky se nepoužijí: libovolný příkaz, skok .., host se znaky shellu, hooks a skrytá složka."""
    vzory = pojistka.ssh_cteci_vzory({"ssh_cteni": [
        {"host": "vps", "prikaz": "sudo reboot", "cesta_api": True}, {"host": "vps; x", "prikaz": "/opt/a.sh", "cesta_api": True},
        {"host": "vps", "prikaz": "/opt/x/../y.sh", "cesta_api": True}, {"host": "vps", "prikaz": "/opt/a.sh'; rm x; '", "cesta_api": True},
        {"host": "vps", "prikaz": "/opt/a.sh", "rezimy": ["sql|.*"]}, "text", {"host": "vps", "prikaz": "/opt/a.sh"}]})
    vyjimky = pojistka._nejsou_kontroly({"nejsou_kontroly": ["hooks/pojistka.py", ".x/pojistka.py", "pojistka.py",
                                                            "src/jiny.py", 5, "src/modul/pojistka.py"]})
    spatne = pojistka.ssh_cteci_vzory({"ssh_cteni": "x"}) + pojistka._nejsou_kontroly({"nejsou_kontroly": "x"})
    return vzory == [] and vyjimky == ["modul"] and spatne == [], f"{len(vzory)} vzorů, výjimky {vyjimky}, {spatne}"


ulohy.append(("nastavení projektu: neplatné položky", neplatne_vyjimky, None))
ulohy.append(("hook: python čtení pojistky", lambda: hook(bash(f"python -c \"print(open('{_H}').read())\"")), "PROJDE"))
ulohy.append(("hook: room-cli thread archive --self",lambda: hook(bash("room-cli thread archive --self")), "PROJDE"))
ulohy.append(("codex: room-cli instructions set", lambda: hook({"tool_input": {"command": "room-cli instructions set x"}}, "--exit-code"), "deny"))
ulohy.append(("hook: tool_input není slovník", lambda: hook({"tool_name": SQL, "tool_input": "x"}), "deny"))


# Pojistka při vlastní chybě zakazuje (audit Brixyy/agent-kit#275, krok 5): neplatný vstup i pád uvnitř.
def surovy(vstup, *argumenty):
    v = subprocess.run([sys.executable, "-I", HOOK, *argumenty], input=vstup, capture_output=True,
                       env=PROSTREDI, cwd=MIMO)
    if "--exit-code" in argumenty:
        return "deny" if v.returncode == 2 else f"PROJDE (kód {v.returncode})"
    return "deny" if v.returncode == 0 and b'"deny"' in v.stdout else f"PROJDE (kód {v.returncode})"


def pad_uvnitr():
    """Pojistka s chybou v posouzení (riziko_nastroje vyhodí výjimku) musí zakázat, ne spadnout s kódem 1."""
    slozka = tempfile.mkdtemp()
    with open(HOOK, encoding="utf-8") as f:
        kod = f.read().replace("def riziko_nastroje(data, v_podprocesu=True):\n",
                               "def riziko_nastroje(data, v_podprocesu=True):\n    raise RuntimeError('test')\n", 1)
    rozbita = os.path.join(slozka, "pojistka.py")
    with open(rozbita, "w", encoding="utf-8") as f:
        f.write(kod)
    shutil.copy(os.path.join(os.path.dirname(HOOK), "spolecne.py"), slozka)
    v = subprocess.run([sys.executable, "-I", rozbita], input=json.dumps(bash("git status")), capture_output=True,
                       text=True, encoding="utf-8", env=PROSTREDI, cwd=MIMO)
    return "deny" if v.returncode == 0 and '"deny"' in v.stdout and "RuntimeError" in v.stdout else f"PROJDE (kód {v.returncode})"


for popis, vstup in [("neplatný JSON", b"{x"), ("prázdný vstup", b""), ("seznam místo objektu", b"[1, 2]"),
                     ("text místo objektu", b'"git push"'), ("neplatné UTF-8", b'{"tool_name": "\xff"}')]:
    ulohy.append(("pád: " + popis, lambda v=vstup: surovy(v), "deny"))
    ulohy.append(("pád codex: " + popis, lambda v=vstup: surovy(v, "--exit-code"), "deny"))
ulohy.append(("pád: chyba uvnitř posouzení", pad_uvnitr, "deny"))


def bez_modulu(*argumenty, modul=None):
    """Kopie pojistky bez hooks/spolecne.py vedle sebe (neúplná instalace) nebo s poškozeným modulem zakáže,
    nespadne (krok 21, review #306)."""
    slozka = tempfile.mkdtemp()
    shutil.copy(HOOK, slozka)
    if modul is not None:
        with open(os.path.join(slozka, "spolecne.py"), "w", encoding="utf-8") as f:
            f.write(modul)
    v = subprocess.run([sys.executable, "-I", os.path.join(slozka, "pojistka.py"), *argumenty], input=json.dumps(bash("ls")),
                       capture_output=True, text=True, encoding="utf-8", env=PROSTREDI, cwd=MIMO)
    if argumenty:
        return "deny" if v.returncode == 2 and "spolecne.py" in v.stderr else f"PROJDE (kód {v.returncode})"
    return "deny" if v.returncode == 0 and '"deny"' in v.stdout and "spolecne.py" in v.stdout else f"PROJDE (kód {v.returncode})"


ulohy.append(("pád: chybí společný modul", bez_modulu, "deny"))
ulohy.append(("pád codex: chybí společný modul", lambda: bez_modulu("--exit-code"), "deny"))
for nazev, modul in [("ukončí proces", "import sys\nsys.exit(0)\n"), ("chyba syntaxe", "def (\n"),
                     ("výjimka při načtení", "raise RuntimeError('x')\n")]:
    ulohy.append((f"pád: poškozený modul ({nazev})", lambda m=modul: bez_modulu(modul=m), "deny"))
    ulohy.append((f"pád codex: poškozený modul ({nazev})", lambda m=modul: bez_modulu("--exit-code", modul=m), "deny"))
zacatek = time.time()
with concurrent.futures.ThreadPoolExecutor(max_workers=max(2, min(8, os.cpu_count() or 2))) as pool:
    vysledky = list(pool.map(lambda u: u[1](), ulohy))
for (popis, _, ocekavano), skutecne in zip(ulohy, vysledky):
    if ocekavano is None:
        zapis(skutecne[0], popis + ": " + skutecne[1])
    else:
        zapis(skutecne == ocekavano, str(skutecne).ljust(7) + popis)
print(f"hook ve vlastních procesech ({len(ulohy)} úloh): {time.time() - zacatek:.1f} s")

print("VŠE OK" if not chyby else f"{chyby} CHYB")
sys.exit(1 if chyby else 0)
