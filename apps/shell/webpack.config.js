const path = require("path");
const HtmlWebpackPlugin = require("html-webpack-plugin");
const { ModuleFederationPlugin } = require("webpack").container;
const deps = require("./package.json").dependencies;

// --- Remote resolution ---------------------------------------------------
// In production all apps are served from the same CloudFront distribution
// under stable path prefixes (/tasks/, /analytics/). The remoteEntry.js
// files are resolved relative to the current origin, so no absolute URL
// is needed.
//
// Locally, each remote runs on its own dev-server port, so we use
// absolute localhost URLs only in development.

module.exports = (_, argv) => {
    const isProd = argv.mode === "production";

    const TASKS_REMOTE_ENTRY = isProd
        ? "/tasks/remoteEntry.js"
        : `${process.env.TASKS_BASE_URL || "http://localhost:3001"}/tasks/remoteEntry.js`;

    const ANALYTICS_REMOTE_ENTRY = isProd
        ? "/analytics/remoteEntry.js"
        : `${process.env.ANALYTICS_BASE_URL || "http://localhost:3002"}/analytics/remoteEntry.js`;

    return {
        entry: "./src/index.ts",
        mode: isProd ? "production" : "development",
        devtool: isProd ? "source-map" : "eval-source-map",
        output: {
            path: path.resolve(__dirname, "dist"),
            publicPath: "auto",
            clean: true,
        },
        resolve: {
            extensions: [".ts", ".tsx", ".js", ".jsx"],
        },
        devServer: {
            port: 3000,
            historyApiFallback: true,
            static: path.resolve(__dirname, "dist"),
            hot: true,
        },
        module: {
            rules: [
                {
                    test: /\.tsx?$/,
                    exclude: /node_modules/,
                    use: {
                        loader: "ts-loader",
                        options: { transpileOnly: true },
                    },
                },
                {
                    test: /\.css$/,
                    use: ["style-loader", "css-loader"],
                },
            ],
        },
        plugins: [
            new ModuleFederationPlugin({
                name: "shell",
                remotes: {
                    tasks: `tasks@${TASKS_REMOTE_ENTRY}`,
                    analytics: `analytics@${ANALYTICS_REMOTE_ENTRY}`,
                },
                shared: {
                    react: { singleton: true, requiredVersion: deps.react },
                    "react-dom": {
                        singleton: true,
                        requiredVersion: deps["react-dom"],
                    },
                },
            }),
            new HtmlWebpackPlugin({ template: "./public/index.html" }),
        ],
    };
};
