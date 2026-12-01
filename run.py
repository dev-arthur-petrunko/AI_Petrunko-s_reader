"""Точка входу для локальної розробки та деплою на Render."""

from app import app

if __name__ == "__main__":
    # threaded=True: паралельні запити TTS (префетч наступних абзаців)
    # не чергуємось в один потік — інакше «довго грузить» між абзацами
    app.run(debug=True, port=5000, threaded=True)
