# Logging in to the Jetson

> **10 December 2026:** the key files are no longer kept in this repo. `haro-bench-key` stays only on the computer it was set up on, in this folder, and git ignores it. Where the text below says the key is "in this folder" or "in the repo", that now means your own copy.

The Jetson is the small computer that runs the arm. Its name is `nano`. Its user is `jetson`.

The file `haro-bench-key` in this folder is a login key made for you on 9 December 2026. It is locked with a passphrase. The passphrase is not in this repo. It is in the email that pointed you here.

## From a Mac or Linux computer on the home network

1. Get this repo onto the computer (`git clone`, or download it from GitHub).
2. In a terminal, in the repo folder:
   `chmod 600 login/haro-bench-key`
3. Log in:
   `ssh -i login/haro-bench-key jetson@10.0.0.182`
4. Type the passphrase from the email when asked.

## Good to know

- The address 10.0.0.182 only works on the home network. The name `<jetson-hostname>` only works on a computer that is on the project's Tailscale network.
- The key lets you in as the `jetson` user, which can do anything on that computer.
- The bench page needs no login: `http://10.0.0.182:8380/`.
- To take this key away, delete the line ending `dad-haro-bench-2026-12-09` from `~/.ssh/authorized_keys` on the Jetson.
- This key is separate from the one the automation uses.
