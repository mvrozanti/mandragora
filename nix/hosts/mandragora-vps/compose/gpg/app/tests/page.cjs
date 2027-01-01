const fs = require("fs");
const vm = require("vm");
const [, , library, page, keyFile, verb] = process.argv;
for (const file of [library, page]) vm.runInThisContext(fs.readFileSync(file, "utf8") + (file === library ? ";globalThis.openpgp = openpgp;" : ""));
(async () => {
  const key = await openpgp.readKey({ armoredKey: fs.readFileSync(keyFile, "utf8") });
  const input = fs.readFileSync(0, "utf8");
  const answer = {
    seal: async () => pgpPage.seal(key, pgpPage.compose(JSON.parse(input))),
    limit: async () => String(pgpPage.limit),
    fill: async () => pgpPage.seal(key, "x".repeat(pgpPage.limit)),
    check: async () => JSON.stringify(await pgpPage.check(key, input).catch((e) => ({ state: "error", why: e.message }))),
    uses: async () => JSON.stringify({ sign: (await key.getSigningKey()).getFingerprint(), encrypt: (await key.getEncryptionKey()).getFingerprint() }),
  }[verb];
  process.stdout.write(await answer());
})().catch((e) => { console.error(e.message); process.exit(1); });
