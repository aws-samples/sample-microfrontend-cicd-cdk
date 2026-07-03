const path = require("path");
const HtmlWebpackPlugin = require("html-webpack-plugin");
const { ModuleFederationPlugin } = require("webpack").container;
const deps = require("./package.json").dependencies;

// Every remote is mounted at a stable path prefix, so the only thing
// that changes between local and prod is the base URL (host + port).
const PUBLIC_PATH = "/tasks/";

module.exports = (_, argv) => {
    const isProd = argv.mode === "production";

    return {
        entry: "./src/index.ts",
        mode: isProd ? "production" : "development",
        devtool: isProd ? "source-map" : "eval-source-map",
        output: {
            path: path.resolve(__dirname, "dist"),
            // 'auto' for BOTH dev and prod. Module Federation relies on the
            // remote inferring its publicPath at runtime from the URL where
            // remoteEntry.js was loaded. Pinning a string here makes chunks
            // resolve relative to the HOST origin (the shell), not the
            // remote's origin, which breaks cross-origin chunk loading.
            publicPath: "auto",
            clean: true,
        },
        resolve: { extensions: [".ts", ".tsx", ".js", ".jsx"] },
        devServer: {
            port: 3001,
            historyApiFallback: { index: `${PUBLIC_PATH}index.html` },
            headers: { "Access-Control-Allow-Origin": "*" },
            static: false,
            hot: true,
            // Dev server mounts everything under /tasks/ so the local URL
            // layout matches prod. 'auto' publicPath above still lets chunks
            // resolve from the runtime origin.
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
                name: "tasks",
                filename: "remoteEntry.js",
                exposes: { "./TasksApp": "./src/TasksApp" },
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
