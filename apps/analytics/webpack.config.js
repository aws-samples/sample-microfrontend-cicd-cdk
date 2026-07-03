const path = require("path");
const HtmlWebpackPlugin = require("html-webpack-plugin");
const { ModuleFederationPlugin } = require("webpack").container;
const deps = require("./package.json").dependencies;

const PUBLIC_PATH = "/analytics/";

module.exports = (_, argv) => {
    const isProd = argv.mode === "production";

    return {
        entry: "./src/index.ts",
        mode: isProd ? "production" : "development",
        devtool: isProd ? "source-map" : "eval-source-map",
        output: {
            path: path.resolve(__dirname, "dist"),
            // 'auto' lets Module Federation infer the publicPath at runtime from
            // the URL where remoteEntry.js is loaded, so chunks load from the
            // remote's origin even when consumed cross-origin by the shell.
            publicPath: "auto",
            clean: true,
        },
        resolve: { extensions: [".ts", ".tsx", ".js", ".jsx"] },
        devServer: {
            port: 3002,
            historyApiFallback: { index: `${PUBLIC_PATH}index.html` },
            headers: { "Access-Control-Allow-Origin": "*" },
            static: false,
            hot: true,
            // Dev server mounts everything under /analytics/ so local URLs
            // mirror the prod path layout.
            devMiddleware: { publicPath: PUBLIC_PATH },
            setupMiddlewares: (middlewares, devServer) => {
                devServer.app.get("/", (_req, res) =>
                    res.redirect(PUBLIC_PATH),
                );
                return middlewares;
            },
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
                { test: /\.css$/, use: ["style-loader", "css-loader"] },
            ],
        },
        plugins: [
            new ModuleFederationPlugin({
                name: "analytics",
                filename: "remoteEntry.js",
                exposes: { "./AnalyticsApp": "./src/AnalyticsApp" },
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
