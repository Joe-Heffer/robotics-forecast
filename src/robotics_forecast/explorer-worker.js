// Runs the project's Python model in the browser, off the main thread.
const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/";
let ready = null;

async function start(modules, version) {
  const { loadPyodide } = await import(PYODIDE + "pyodide.mjs");
  const fetchFile = async (name) => {
    const response = await fetch(`py/${name}?v=${version}`);
    if (!response.ok) throw new Error(`could not load ${name}`);
    return new Uint8Array(await response.arrayBuffer());
  };
  const names = modules.map((m) => `${m}.py`);
  const [python, inputs, ...sources] = await Promise.all([
    loadPyodide({ indexURL: PYODIDE, packages: ["numpy", "pyyaml"] }),
    fetchFile("assumptions.yaml"),
    ...names.map(fetchFile),
  ]);
  python.FS.mkdirTree("/app/robotics_forecast");
  python.FS.writeFile("/app/assumptions.yaml", inputs);
  names.forEach((name, i) =>
    python.FS.writeFile(`/app/robotics_forecast/${name}`, sources[i])
  );
  python.runPython("import sys; sys.path.insert(0, '/app')");
  return python.pyimport("robotics_forecast.explorer");
}

self.onmessage = async ({ data }) => {
  try {
    ready = ready || start(data.modules, data.version).catch((error) => {
      ready = null;
      throw error;
    });
    const explorer = await ready;
    const result = explorer.run_json("/app/assumptions.yaml", JSON.stringify(data.choices));
    self.postMessage({ id: data.id, result: JSON.parse(result) });
  } catch (error) {
    self.postMessage({ id: data.id, error: String((error && error.message) || error) });
  }
};
