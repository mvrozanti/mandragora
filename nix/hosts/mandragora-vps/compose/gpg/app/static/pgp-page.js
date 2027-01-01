globalThis.pgpPage = {
  limit: 47000,

  compose({ message, name = "", reply = "" }) {
    const head = [];
    if (name.trim()) head.push("From: " + name.trim());
    if (reply.trim()) head.push("Reply to: " + reply.trim());
    return (head.length ? head.join("\n") + "\n\n" : "") + message.trim() + "\n";
  },

  size(text) {
    return new TextEncoder().encode(text).length;
  },

  async seal(key, text) {
    return openpgp.encrypt({ message: await openpgp.createMessage({ text }), encryptionKeys: key });
  },

  async check(key, raw) {
    const text = raw.trim();
    const clear = text.includes("-----BEGIN PGP SIGNED MESSAGE-----");
    if (!clear && !text.includes("-----BEGIN PGP MESSAGE-----")) return { state: "unsigned" };
    const message = clear
      ? await openpgp.readCleartextMessage({ cleartextMessage: text })
      : await openpgp.readMessage({ armoredMessage: text });
    const { data, signatures } = await openpgp.verify({ message, verificationKeys: key });
    const mine = signatures.filter((s) => key.getKeys(s.keyID).length);
    if (!signatures.length) return { state: "unsigned" };
    if (!mine.length) return { state: "other", keyId: signatures[0].keyID.toHex().toUpperCase() };
    for (const s of mine) {
      try {
        await s.verified;
        return { state: "valid", text: data, when: (await s.signature).packets[0].created };
      } catch {}
    }
    return { state: "invalid" };
  },
};
