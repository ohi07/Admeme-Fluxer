# Contributing

Help with testing, code, documentation and accessibility is welcome. Check [issues](https://github.com/ohi07/Admeme-Fluxer/issues) before starting a large change. Describe what you want to try and ask for a partner if useful.

Fork, create a branch and follow the Python setup in the README. Run `python -m unittest -v` without a token. Keep changes focused and add a small test for new behavior. Open a draft pull request for early feedback.

## Private test guild checklist

- Confirm startup and !help on the hosted service or your own instance.
- Send two messages within one minute and verify one award using !rank.
- Try !set cooldown as an ordinary member and confirm settings stay unchanged.
- Join voice with two people, mute one and check both ranks after a minute.
- Link a temporary cosmetic role, then try !claim with an eligible member.
- Verify warning history is unavailable outside a private staff channel.
- Restart and confirm scores persist.

Report the instance version, platform, steps and expected versus observed behavior. Replace identifiers with fictional values. Never submit credentials, real warning reasons, raw gateway captures or private messages. Use private vulnerability reporting if available for security concerns.
