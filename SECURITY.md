# Security Policy

## Supported Versions

This project is currently released from the main development branch. Please use the latest public version when reporting security issues.

## Reporting a Vulnerability

If you find a security issue, report it privately before opening a public issue. Use GitHub private vulnerability reporting when it is enabled for the repository; otherwise contact the maintainer through the private security contact listed on the project page. Include:

- A short description of the vulnerability.
- Steps to reproduce it.
- The affected component or script.
- Any suggested mitigation, if available.

## Secret Handling

Do not commit API keys, provider tokens, hCaptcha secrets, local `config.yaml`, `auth.json`, `.env`, generated traces, screenshots, or evaluation outputs.

If a credential is accidentally committed or shared, rotate it immediately and remove it from the repository history before publishing the project.

## Responsible Use

HLL is intended for controlled benchmark and safety-analysis environments. Do not use this code to attack, bypass, or probe live third-party CAPTCHA deployments without authorization.
