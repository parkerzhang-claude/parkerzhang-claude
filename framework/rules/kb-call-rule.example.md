# Docs lookup rule (example)

When to look up official docs:
- A command, script or config failed or had no effect: look it up, then change it.
- Before installing or upgrading software.
- Before changing a production server, network device, firewall or sshd.

Everything else: do it first, then confirm the effect.

How: `kb-query "<software + version + exact option>"`. Three tries at most, then fetch the vendor's page.

What the result means: reference material. Compare it with the version actually on the target machine (`--version`, `/etc/os-release`) and decide for yourself. Only the lookup is required. Following the result is not.

Template placeholders such as `{{ value }}` come from the rendered official page, not from a guess.
