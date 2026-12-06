"""单实例锁:防止多开程序导致两个实例互相覆盖数据文件。"""

import hashlib
from pathlib import Path

from PySide6.QtCore import QLockFile, QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket


class SingleInstance:
    """进程存活期间持有锁文件;进程退出(含崩溃)后锁自动释放。"""

    def __init__(self, data_dir: Path):
        data_dir.mkdir(parents=True, exist_ok=True)
        self._path = data_dir / "app.lock"
        self._lock = QLockFile(str(self._path))
        self._lock.setStaleLockTime(0)  # 崩溃残留锁由 QLockFile 自动识别清理

    def try_acquire(self, timeout_ms: int = 0) -> bool:
        # 0 = 不等待,拿不到立即返回;重启场景传正值等待旧进程释放锁
        return self._lock.tryLock(timeout_ms)

    def take_over(self) -> bool:
        """把唤不起来的锁当作残留:删掉锁文件后重新抢一次。

        崩溃残留、PID 被别的 python 进程复用、旧版本实例(没有唤醒
        通道)都会让锁看起来"有人持有"却怎么也唤不动。不删掉它就
        永远起不来,比多开一次更糟。
        """
        try:
            self._path.unlink()
        except FileNotFoundError:
            pass
        except OSError:
            return False  # 文件正被持有进程打开,Windows 上删不掉
        # 换一个新的 QLockFile:失败过的对象可能仍认为锁在自己手里
        self._lock = QLockFile(str(self._path))
        self._lock.setStaleLockTime(0)
        return self._lock.tryLock(0)

    def exists(self) -> bool:
        """锁文件当前是否存在。

        tryLock 失败时用它区分两种情况:文件在 = 真有人占着;文件不在
        = 目录根本写不进去(受限环境),不能误报成"已在运行"。
        """
        return self._path.exists()

    def holder_info(self) -> str:
        """读出锁文件里记录的持有者(pid/程序名/主机),用于诊断。"""
        try:
            lines = self._path.read_text(encoding="utf-8").splitlines()
        except OSError as exc:
            return f"锁文件读不到:{exc}"
        return " / ".join(line for line in lines[:3] if line) or "锁文件为空"


class InstanceChannel(QObject):
    """已有实例的唤醒通道:第二个进程连上来,第一个进程把窗口叫出来。

    窗口默认不显示,光靠 QLockFile 只能判断"已在运行"却无法唤起,
    用户双击快捷方式后会以为程序坏了。通道名取数据目录的哈希,
    多数据目录(便携版/调试实例)互不干扰。
    """

    show_requested = Signal()

    def __init__(self, data_dir: Path):
        super().__init__()
        digest = hashlib.sha1(str(data_dir).encode("utf-8")).hexdigest()[:16]
        self._name = f"MyToDo-{digest}"
        self._server = None

    def host(self) -> bool:
        """拿到单实例锁之后调用,开始监听唤醒请求。

        返回 False 表示监听没建起来:此时别的实例唤不动本进程,
        调用方应当记录下来,避免出现"锁有人持有却永远不响应"。
        """
        QLocalServer.removeServer(self._name)  # 清理崩溃残留的命名管道
        self._server = QLocalServer()
        self._server.newConnection.connect(self._on_connection)
        return self._server.listen(self._name)

    def notify_existing(self, attempts: int = 4, wait_ms: int = 400) -> bool:
        """尽力唤起已有实例;连不上说明它正在退出、已无响应或是旧版本。

        只建立连接、不发送内容:唤醒语义由"连上"本身表达,避免
        Windows 命名管道上"连上了但数据还没到"导致的丢失。
        多次重试是为了盖住对方"刚拿到锁、还没开始监听"的瞬间。
        """
        for _ in range(max(1, attempts)):
            sock = QLocalSocket()
            sock.connectToServer(self._name)
            if sock.waitForConnected(wait_ms):
                sock.disconnectFromServer()
                return True
            sock.abort()
        return False

    def _on_connection(self) -> None:
        while self._server.hasPendingConnections():
            conn = self._server.nextPendingConnection()
            conn.disconnected.connect(conn.deleteLater)
            conn.disconnectFromServer()
            self.show_requested.emit()
