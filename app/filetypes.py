"""Extensions de fichiers connues et types MIME complémentaires."""

WEB_EXT = {".html", ".htm", ".xhtml", ".svg"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".ico", ".avif"}
VIDEO_EXT = {".mp4", ".webm", ".mkv", ".mov", ".m4v", ".avi", ".ogv",
             ".mpeg", ".mpg", ".mpe", ".wmv", ".flv", ".f4v", ".3gp", ".3g2", ".m2ts", ".vob", ".asf", ".divx"}
AUDIO_EXT = {".mp3", ".wav", ".ogg", ".m4a", ".flac", ".opus", ".aac",
             ".wma", ".oga", ".weba", ".aif", ".aiff", ".mka", ".amr", ".ac3", ".ape"}

BINARY_EXT = {
    ".zip", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".7z", ".rar", ".iso", ".exe", ".dll",
    ".so", ".bin", ".o", ".pyc", ".class", ".jar", ".apk", ".deb", ".sqlite", ".sqlite3",
    ".db", ".xlsx", ".xls", ".docx", ".doc", ".pptx", ".odt", ".ods", ".ttf", ".otf",
    ".woff", ".woff2",
    # documents bureautiques (archives ou formats binaires) et installeurs : jamais lisibles comme du texte
    ".ppt", ".pps", ".ppsx", ".odp", ".odg", ".xlsm", ".xlsb", ".docm", ".dotx", ".pptm", ".epub", ".mobi", ".djvu",
    ".pages", ".numbers", ".msi", ".dmg", ".appimage", ".rpm", ".whl",
}

TEXT_EXT = {
    ".txt", ".rtf", ".srt", ".vtt", ".csv", ".tsv", ".log", ".ini", ".cfg", ".conf", ".env", ".lock",
    ".gitignore", ".rst", ".tex", ".bib", ".diff", ".patch", ".properties", ".service",
}

CODE_EXT = {
    ".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".java", ".c", ".h", ".cpp", ".hpp",
    ".cc", ".rs", ".go", ".php", ".rb", ".sh", ".bash", ".zsh", ".sql", ".css", ".scss",
    ".json", ".yml", ".yaml", ".toml", ".xml", ".lua", ".md", ".ipynb",
}

# Extensions partagées par deux formats : « .ts » est du code TypeScript OU une vidéo MPEG Transport Stream. L'extension ne suffit pas :
# le contenu tranche (voir filesystem.is_mpegts). Elle reste dans CODE_EXT : sans signature MPEG-TS, c'est du code source.
AMBIGUOUS_VIDEO_EXT = {".ts"}
MPEGTS_MIME = "video/mp2t"
TYPESCRIPT_MIME = "text/typescript"

MD_EXT = {".md", ".markdown", ".mdown", ".mkd"}   # fichiers Markdown : aperçu rendu (/preview)
CODE_EXT |= MD_EXT

# Catégorie « Documents » de la barre latérale, quel que soit le type technique du fichier (kind_of) : un .docx est « binary » pour
# le menu, mais c'est bien un document. PDF et pages web (kind_of) sont classés à part, dans category_of.
DOCUMENT_EXT = {
    ".pdf", ".txt", ".rtf", ".csv", ".tsv", ".doc", ".docx", ".docm", ".dotx", ".xls", ".xlsx", ".xlsm", ".xlsb",
    ".ppt", ".pptx", ".pptm", ".pps", ".ppsx", ".odt", ".ods", ".odp", ".odg", ".epub", ".mobi", ".djvu", ".pages", ".numbers",
    ".md", ".markdown", ".mdown", ".mkd", ".tex", ".rst",
}

EXTRA_MIME = {
    ".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css",
    ".html": "text/html", ".htm": "text/html", ".svg": "image/svg+xml",
    ".json": "application/json", ".webp": "image/webp", ".avif": "image/avif",
    ".mkv": "video/x-matroska", ".m4a": "audio/mp4", ".woff2": "font/woff2",
    ".mjs": "text/javascript", ".wasm": "application/wasm", ".ftl": "text/plain", ".map": "application/json",
    ".mp3": "audio/mpeg", ".wav": "audio/wav", ".ogg": "audio/ogg", ".opus": "audio/ogg",
    ".flac": "audio/flac", ".aac": "audio/aac",
    # Vidéos : sous Windows, `mimetypes` lit le registre, où ces extensions n'ont souvent aucun type (surtout sur Windows Server) ;
    # le serveur répondrait « application/octet-stream » et, avec « nosniff », le navigateur refuserait de lire la vidéo.
    ".mp4": "video/mp4", ".m4v": "video/mp4", ".webm": "video/webm", ".mov": "video/quicktime",
    ".avi": "video/x-msvideo", ".ogv": "video/ogg",
    ".mpeg": "video/mpeg", ".mpg": "video/mpeg", ".mpe": "video/mpeg", ".vob": "video/mpeg", ".wmv": "video/x-ms-wmv",
    ".flv": "video/x-flv", ".f4v": "video/mp4", ".3gp": "video/3gpp", ".3g2": "video/3gpp2", ".m2ts": "video/mp2t",
    ".asf": "video/x-ms-asf", ".divx": "video/x-msvideo",
    ".wma": "audio/x-ms-wma", ".oga": "audio/ogg", ".weba": "audio/webm", ".aif": "audio/aiff", ".aiff": "audio/aiff",
    ".mka": "audio/x-matroska", ".amr": "audio/amr", ".ac3": "audio/ac3", ".ape": "audio/x-ape",
}
