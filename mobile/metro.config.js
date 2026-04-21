const { getDefaultConfig } = require("expo/metro-config");
const { withNativeWind } = require("nativewind/metro");
const path = require("path");

const projectRoot = __dirname;
const workspaceRoot = path.resolve(projectRoot, "..");

const config = getDefaultConfig(projectRoot);

config.watchFolders = [workspaceRoot];
config.resolver.nodeModulesPaths = [
  path.resolve(projectRoot, "node_modules"),
  path.resolve(workspaceRoot, "node_modules"),
];
config.resolver.disableHierarchicalLookup = true;
// @types/* shadows real packages (react, react-native) when hoisted —
// metro resolves via package.json "main" which for @types points to .d.ts.
config.resolver.blockList = [/(^|\/)node_modules\/@types\/.*/];

module.exports = withNativeWind(config, { input: "./global.css" });
