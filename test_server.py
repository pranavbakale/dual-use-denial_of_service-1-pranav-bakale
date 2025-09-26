from flask import Flask, request, jsonify
import logging

app = Flask(__name__)
logging.basicConfig(level=logging.INFO)

@app.route("/", methods=["GET", "POST"])
@app.route("/health", methods=["GET"])
def health():
    app.logger.info("Received %s request to %s from %s headers=%s", request.method, request.path, request.remote_addr, dict(request.headers))
    return jsonify({"status": "ok", "path": request.path}), 200

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)