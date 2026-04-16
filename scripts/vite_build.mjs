import childProcess from "node:child_process";
import { syncBuiltinESMExports } from "node:module";
import { resolve } from "node:path";

const originalExec = childProcess.exec;

childProcess.exec = function patchedExec(command, options, callback) {
  let resolvedOptions = options;
  let resolvedCallback = callback;

  if (typeof resolvedOptions === "function") {
    resolvedCallback = resolvedOptions;
    resolvedOptions = undefined;
  }

  if (command === "net use") {
    queueMicrotask(() => {
      resolvedCallback?.(null, "", "");
    });

    return {
      kill() {
        return true;
      },
      on() {
        return this;
      },
      once() {
        return this;
      },
      stderr: null,
      stdin: null,
      stdout: null,
    };
  }

  return originalExec.call(this, command, resolvedOptions, resolvedCallback);
};

syncBuiltinESMExports();

const { build } = await import("vite");

await build({
  root: "static",
  appType: "mpa",
  build: {
    outDir: "../dist",
    emptyOutDir: true,
    minify: false,
    target: "esnext",
    rollupOptions: {
      input: {
        index: resolve(process.cwd(), "static/index.html"),
        form: resolve(process.cwd(), "static/form.html"),
      },
    },
  },
});
