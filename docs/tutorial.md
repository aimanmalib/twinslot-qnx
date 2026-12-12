# Codelab: teach the verifier a new refusal

In this codelab I add one check to the twinslot update verifier and prove it with an attack. You need a Linux machine with gcc, GNU make, `patch`, OpenSSL 3 development files and Python 3.

**Educational prototype, not production automotive software.** The keys in this repository are test keys.

You will:

1. build an update that never expires and watch the verifier accept it;
2. add a limit to `config/client.conf` and one check to `src/core/verify.c`;
3. watch the same update get refused with a new, named reason;
4. confirm that the seven existing scenarios still give their verdicts.

`tests/test_tutorial.py` runs every command and applies the patch from this page in a scratch copy of the repository, so the outputs below are what the code really prints.

## Why this check

An update client asks a server for `timestamp.json` every time it looks for updates. That file is signed with the timestamp key and carries an `expires` date. The `freeze` scenario already shows what the expiry is for: a server that keeps replaying old metadata is refused once the date passes.

Now picture a thief who holds only the timestamp key. They can sign a timestamp that expires in a hundred years. Every check is still signed by the right key, versions do not go down, and nothing ever expires, so a car can be kept on old software for as long as the thief likes. Uptane-style designs answer this with short lifetimes for the timestamp role. twinslot publishes timestamps that live 30 days (`expires_after` in `config/release.conf`), but the client never checks how long a timestamp it receives says it will live. That is the gap we close.

## Step 1: build and run the tests

```sh
make check
```

The host build is strict C11 with `-Werror`; `make check` also runs the Python test suite. Everything should pass before you change anything.

## Step 2: build the attack

`tools/ts-repo` signs update repositories with the demo test keys. Any value in `config/release.conf` can be overridden on its command line. Here the metadata lifetime becomes 100 years, and the result is dropped into a copy of the `update-ok` scenario:

<!-- codelab:attack -->
```sh
rm -rf build/forever-repo build/forever
build/host/bin/ts-repo publish --conf config/release.conf \
    --image scenarios/attacks/update-ok/repo/image/targets/vehicle-app \
    --out build/forever-repo expires_after=3153600000
cp -R scenarios/attacks/update-ok build/forever
rm -rf build/forever/repo && mkdir build/forever/repo
cp -R build/forever-repo/director build/forever-repo/image build/forever/repo/
build/host/bin/ts-verify --client config/client.conf --scenario build/forever
```

Today the verifier accepts it:

<!-- codelab:before -->
```text
ACCEPTED vehicle-app version 2 (37 bytes, sha256 8c88e826820300a07ec8665a3ff927102e3c327e6ff91c545827e644c778c9d0)
```

Every signature is valid, so nothing in the current chain of checks objects.

## Step 3: add the limit and the check

The limit is a value, so it goes in `config/client.conf`, next to the other client limits. The code reads it and keeps no copy. The check needs a new reason name, `lifetime-too-long`, so a log or a dashboard can tell it apart from `expired`.

Save this patch as `lifetime.diff` and apply it from the repository root with `patch -p1 < lifetime.diff`, or make the same edits by hand:

<!-- codelab:patch -->
```diff
--- a/include/twinslot/verify.h
+++ b/include/twinslot/verify.h
@@ -40,6 +40,7 @@
     TS_R_LENGTH_EXCEEDED, /* length-exceeded */
     TS_R_LENGTH_SHORT,    /* length-short */
     TS_R_HASH,            /* target-hash-mismatch */
+    TS_R_LIFETIME,        /* lifetime-too-long */
     TS_R_INTERNAL         /* internal-error */
 };
 
@@ -48,6 +49,7 @@
     int64_t max_meta_bytes;
     int64_t max_target_bytes;
     int64_t max_root_rotations;
+    int64_t max_timestamp_lifetime;
 };
 
 struct ts_verify_args {
--- a/src/core/verify.c
+++ b/src/core/verify.c
@@ -13,7 +13,7 @@
     "none", "missing-file", "malformed", "metadata-too-large", "wrong-type",
     "signature-quorum", "rollback", "expired", "snapshot-mismatch",
     "director-image-mismatch", "length-exceeded", "length-short",
-    "target-hash-mismatch", "internal-error",
+    "target-hash-mismatch", "lifetime-too-long", "internal-error",
 };
 
 const char *ts_reason_name(enum ts_reason reason)
@@ -25,7 +25,8 @@
 {
     return (ts_conf_int(c, "max_meta_bytes", 256, 1 << 20, &lim->max_meta_bytes) == 0 &&
             ts_conf_int(c, "max_target_bytes", 1, INT64_C(1) << 40, &lim->max_target_bytes) == 0 &&
-            ts_conf_int(c, "max_root_rotations", 0, 64, &lim->max_root_rotations) == 0)
+            ts_conf_int(c, "max_root_rotations", 0, 64, &lim->max_root_rotations) == 0 &&
+            ts_conf_int(c, "max_timestamp_lifetime", 60, INT64_C(1) << 40, &lim->max_timestamp_lifetime) == 0)
                ? 0
                : -1;
 }
@@ -187,6 +188,11 @@
         if (not_expired(c, &now->m, what) != 0) {
             return -1;
         }
+        if (i == TS_I_TIMESTAMP && now->m.expires - c->a->now > c->a->limits.max_timestamp_lifetime) {
+            return fail(c, TS_R_LIFETIME, "%s expires in %lld s, limit %lld s", what,
+                        (long long)(now->m.expires - c->a->now),
+                        (long long)c->a->limits.max_timestamp_lifetime);
+        }
     }
     return 0;
 }
--- a/config/client.conf
+++ b/config/client.conf
@@ -11,3 +11,8 @@
 
 # How many root key rotations (<v>.root.json files) one check may follow.
 max_root_rotations = 8
+
+# Longest time a timestamp.json may still be valid when it is checked (seconds).
+# A stolen timestamp key could sign one that never expires and freeze the car
+# on old software for years; this refuses it as lifetime-too-long.
+max_timestamp_lifetime = 2678400
```

What each part does:

- `include/twinslot/verify.h`: a new reason code, placed before `TS_R_INTERNAL` because `ts_reason_name` uses that as its upper bound, and a new field in `struct ts_limits`.
- `src/core/verify.c`: the reason's name at the same position in `reason_names`, the limit read by `ts_limits_load` (which refuses a client file without it), and the check in `check_chain`. It runs after the signature, version and expiry checks of each repository's timestamp, so a forged file still fails on its signature first. The clock is `c->a->now`, injected by the caller like every other time in the core, never read from the system.
- `config/client.conf`: 31 days. The demo publisher uses 30 days, so a timestamp checked straight after publishing passes.

Rebuild:

```sh
make host
```

## Step 4: run the attack again

Run the same commands from step 2. Now the verifier refuses the update and says why:

<!-- codelab:after -->
```text
REJECTED lifetime-too-long (director timestamp.json expires in 3153596400 s, limit 2678400 s)
```

## Step 5: check nothing else moved

```sh
bash scripts/run-attacks.sh
```

The last line must still read `7/7 scenarios gave the expected verdict`. A new check that also refused the good update, or changed the reason of another attack, would show up here.

## Going further

- Make it a committed scenario: add a `scenario forever …` line to `scripts/make-attacks.sh` that publishes with `expires_after=3153600000` and expects `REJECTED lifetime-too-long`, then run `bash scripts/make-attacks.sh`. The test suite rebuilds every scenario byte for byte, so it will hold you to it.
- Add the reason to the dashboard: a label `r_lifetime-too-long` in `ui/strings.json`, in English and Malay. `tests/test_ui.py` fails until every reason in `src/core/verify.c` has one.
- Ask the AI attacker for it: `tools/attacker_ops.py` lists the operations a generated package may use. A new operation that stretches `expires` would let the attacker find this gap by itself.

## Where this runs

I run this codelab on the host. The verifier is the same portable C11 code on the QNX 8.0 target, built there with `make qnx`; the seven scenarios pass there too, in the target runs committed under `results/qnx/` ([RUN.md](../results/qnx/RUN.md)). `scripts/qnx-attacker.sh` also runs this codelab on the target, in a scratch copy: the attack is accepted, the patch builds with the target's clang, and the attack is refused with the line from step 4 ([attacker.md](../results/qnx/attacker.md)).
