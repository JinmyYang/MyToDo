"""TaskStore 数据层单元测试。"""

import json

from sticky_tasks.task_store import TaskStore


def _group(store):
    """建一个"父项 + 两个子项"的结构,返回 (父, 子1, 子2)。"""
    parent = store.add("本周")
    first = store.add("写周报", parent_id=parent.id)
    second = store.add("回邮件", parent_id=parent.id)
    return parent, first, second


def test_add_and_get(tmp_path):
    store = TaskStore(tmp_path / "tasks.json")
    t = store.add("买牛奶")
    assert t.text == "买牛奶"
    assert t.completed is False
    assert store.get(t.id) is t
    assert len(store.active_tasks()) == 1


def test_complete_moves_to_completed(tmp_path):
    store = TaskStore(tmp_path / "tasks.json")
    t = store.add("任务")
    store.complete(t.id)
    assert t.completed is True
    assert store.active_tasks() == []
    assert len(store.completed_tasks()) == 1


def test_restore_moves_back_to_active(tmp_path):
    store = TaskStore(tmp_path / "tasks.json")
    t = store.add("任务")
    store.complete(t.id)
    store.restore(t.id)
    assert t.completed is False
    assert len(store.active_tasks()) == 1
    assert store.completed_tasks() == []
    assert t.completed_at is None


def test_completed_tasks_are_newest_first_and_timestamp_persists(tmp_path):
    p = tmp_path / "tasks.json"
    store = TaskStore(p)
    older = store.add("先完成")
    newer = store.add("后完成")
    store.complete(older.id)
    older.completed_at = "2026-01-01T10:00:00"
    store.complete(newer.id)
    newer.completed_at = "2026-01-02T10:00:00"
    store.save()

    reloaded = TaskStore(p)
    assert [task.text for task in reloaded.completed_tasks()] == ["后完成", "先完成"]
    assert reloaded.get(newer.id).completed_at == "2026-01-02T10:00:00"


def test_old_json_without_completed_at_remains_compatible(tmp_path):
    p = tmp_path / "tasks.json"
    p.write_text(json.dumps([
        {"id": "old", "text": "旧任务", "completed": True,
         "created_at": "2025-01-01T00:00:00"},
    ]), encoding="utf-8")

    store = TaskStore(p)
    assert store.completed_tasks()[0].completed_at is None


def test_update_text(tmp_path):
    store = TaskStore(tmp_path / "tasks.json")
    t = store.add("旧文本")
    store.update_text(t.id, "新文本")
    assert store.get(t.id).text == "新文本"


def test_apply_tree_layout_persists_and_preserves_history_slots(tmp_path):
    path = tmp_path / "tasks.json"
    store = TaskStore(path)
    first = store.add("第一")
    completed = store.add("已完成")
    second = store.add("第二")
    third = store.add("第三")
    store.complete(completed.id)

    assert store.apply_tree_layout([
        (third.id, 0), (first.id, 0), (second.id, 0),
    ]) is True
    # 历史任务在原位置占位,活跃任务按新顺序填进剩下的槽位
    assert [task.id for task in store.tasks] == [third.id, completed.id, first.id, second.id]

    loaded = TaskStore(path)
    assert [task.id for task in loaded.active_tasks()] == [third.id, first.id, second.id]


def test_delete(tmp_path):
    store = TaskStore(tmp_path / "tasks.json")
    t = store.add("任务")
    store.delete(t.id)
    assert store.get(t.id) is t
    assert t.deleted is True
    assert store.active_tasks() == []
    assert store.history_tasks() == [t]


def test_deleted_task_can_be_restored_from_history(tmp_path):
    store = TaskStore(tmp_path / "tasks.json")
    first = store.add("第一")
    second = store.add("第二")

    store.delete(first.id)
    restored = store.restore_many([first.id])

    assert restored == [first]
    assert [item.id for item in store.tasks] == [first.id, second.id]
    assert [item.id for item in store.active_tasks()] == [first.id, second.id]


def test_history_can_be_permanently_deleted_in_batch(tmp_path):
    store = TaskStore(tmp_path / "tasks.json")
    completed = store.add("已完成")
    deleted = store.add("已删除")
    active = store.add("保留")
    store.complete(completed.id)
    store.delete(deleted.id)

    removed = store.permanent_delete([completed.id, deleted.id])

    assert {task.id for task in removed} == {completed.id, deleted.id}
    assert store.tasks == [active]


def test_deleted_state_persists_roundtrip(tmp_path):
    path = tmp_path / "tasks.json"
    store = TaskStore(path)
    task = store.add("历史任务")
    store.delete(task.id)

    reloaded = TaskStore(path)
    loaded = reloaded.get(task.id)
    assert loaded.deleted is True
    assert loaded.deleted_at is not None
    assert reloaded.history_tasks() == [loaded]


def test_persistence_roundtrip(tmp_path):
    p = tmp_path / "tasks.json"
    s1 = TaskStore(p)
    a = s1.add("任务A")
    s1.add("任务B")
    s1.complete(a.id)

    s2 = TaskStore(p)  # 重新加载
    assert len(s2.tasks) == 2
    assert {t.text for t in s2.tasks} == {"任务A", "任务B"}
    assert len(s2.active_tasks()) == 1
    assert len(s2.completed_tasks()) == 1


def test_empty_text_allowed(tmp_path):
    store = TaskStore(tmp_path / "tasks.json")
    t = store.add("")
    assert t.text == ""
    assert store.get(t.id) is not None  # 空文本任务可以存在(UI 层负责删除)


def test_load_missing_file_is_empty(tmp_path):
    store = TaskStore(tmp_path / "does_not_exist.json")
    assert store.tasks == []


def test_load_corrupt_file_is_empty(tmp_path):
    p = tmp_path / "tasks.json"
    p.write_text("not valid json {{{", encoding="utf-8")
    store = TaskStore(p)
    assert store.tasks == []  # 损坏文件不崩溃
    assert store.load_warning is not None
    assert store.corrupt_backup_path is not None
    assert store.corrupt_backup_path.read_text(encoding="utf-8") == "not valid json {{{"
    assert not p.exists()

    # 后续保存使用新文件，不能覆盖唯一的损坏文件备份。
    store.add("恢复后的任务")
    assert p.exists()
    assert store.corrupt_backup_path.exists()


def test_load_skips_bad_records(tmp_path):
    p = tmp_path / "tasks.json"
    p.write_text(
        '[{"id": "1", "text": "好任务"}, {"no_id": "坏数据"}, {"id": "2", "text": "另一好"}]',
        encoding="utf-8",
    )
    store = TaskStore(p)
    assert len(store.tasks) == 2  # 跳过坏记录,保留好的


# ---- 层级(父项 / 子项)----

def test_task_defaults_to_top_level(tmp_path):
    store = TaskStore(tmp_path / "tasks.json")
    task = store.add("顶层任务")
    assert task.parent_id is None
    assert task.level == 0
    assert task.collapsed is False


def test_add_child_attaches_to_parent(tmp_path):
    store = TaskStore(tmp_path / "tasks.json")
    parent, first, second = _group(store)

    assert first.parent_id == parent.id
    assert second.parent_id == parent.id
    assert first.level == 1 and second.level == 1
    assert [t.id for t in store.ordered_active()] == [parent.id, first.id, second.id]
    assert [t.id for t in store.active_children(parent.id)] == [first.id, second.id]


def test_add_child_stops_at_two_levels(tmp_path):
    store = TaskStore(tmp_path / "tasks.json")
    parent, first, second = _group(store)

    third = store.add("第三层", parent_id=first.id)   # first 自己已经是子项
    assert third.parent_id is None
    assert third.level == 0
    # 父项也不能被塞到别人下面
    other = store.add("新顶层")
    assert store.add("第四层", parent_id=parent.id).parent_id == parent.id
    assert other.parent_id is None


def test_add_child_expands_collapsed_parent(tmp_path):
    store = TaskStore(tmp_path / "tasks.json")
    parent, first, second = _group(store)
    store.toggle_collapse(parent.id)
    assert parent.collapsed is True

    later = store.add("后加的", parent_id=parent.id)

    assert parent.collapsed is False   # 新建的子项要能立刻看见
    assert store.active_children(parent.id)[-1].id == later.id
    assert [t.id for t in store.ordered_active()] == [
        parent.id, first.id, second.id, later.id,
    ]


def test_tree_structure_survives_reload(tmp_path):
    path = tmp_path / "tasks.json"
    store = TaskStore(path)
    parent, first, second = _group(store)
    store.toggle_collapse(parent.id)

    loaded = TaskStore(path)
    assert loaded.get(first.id).parent_id == parent.id
    assert loaded.get(parent.id).collapsed is True
    assert [t.id for t in loaded.active_children(parent.id)] == [first.id, second.id]


def test_collapsed_parent_hides_children_from_visible_list(tmp_path):
    store = TaskStore(tmp_path / "tasks.json")
    parent, first, second = _group(store)
    other = store.add("别的")

    assert [t.id for t in store.visible_active()] == [
        parent.id, first.id, second.id, other.id,
    ]
    store.toggle_collapse(parent.id)
    assert [t.id for t in store.visible_active()] == [parent.id, other.id]
    # 折叠只是显示层的事,数据顺序不变
    assert [t.id for t in store.ordered_active()] == [
        parent.id, first.id, second.id, other.id,
    ]


def test_completing_parent_completes_children(tmp_path):
    store = TaskStore(tmp_path / "tasks.json")
    parent, first, second = _group(store)

    store.complete(parent.id)

    assert store.active_tasks() == []
    assert {t.id for t in store.completed_tasks()} == {
        parent.id, first.id, second.id,
    }
    assert len({t.completed_at for t in store.completed_tasks()}) == 1


def test_restoring_parent_restores_cascaded_children(tmp_path):
    store = TaskStore(tmp_path / "tasks.json")
    parent, first, second = _group(store)
    store.complete(parent.id)

    store.restore(parent.id)

    assert [t.id for t in store.ordered_active()] == [
        parent.id, first.id, second.id,
    ]


def test_restore_keeps_child_completed_before_the_group(tmp_path):
    store = TaskStore(tmp_path / "tasks.json")
    parent, first, second = _group(store)

    store.complete(first.id)          # 子项早就单独完成
    first.completed_at = "2026-01-01T09:00:00"
    store.save()
    store.complete(parent.id)         # 之后整组完成

    store.restore(parent.id)

    assert [t.id for t in store.active_tasks()] == [parent.id, second.id]
    assert store.get(first.id).completed is True


def test_deleting_parent_moves_children_to_history(tmp_path):
    store = TaskStore(tmp_path / "tasks.json")
    parent, first, second = _group(store)
    other = store.add("保留")

    store.delete(parent.id)

    assert [t.id for t in store.active_tasks()] == [other.id]
    assert {t.id for t in store.history_tasks()} == {
        parent.id, first.id, second.id,
    }


def test_permanent_delete_removes_children_too(tmp_path):
    path = tmp_path / "tasks.json"
    store = TaskStore(path)
    parent, first, second = _group(store)
    other = store.add("保留")

    store.permanent_delete([parent.id])

    assert [t.id for t in store.tasks] == [other.id]
    assert TaskStore(path).get(first.id) is None


def test_restoring_child_brings_its_parent_along(tmp_path):
    """父项还在已完成里时,恢复子项要把父项一起带回来,而不是把子项提升成顶层。"""
    store = TaskStore(path := tmp_path / "tasks.json")
    parent, first, second = _group(store)
    store.complete(parent.id)

    store.restore(first.id)

    assert store.get(first.id).parent_id == parent.id
    assert [t.id for t in store.active_tasks()] == [parent.id, first.id]
    assert [t.id for t in store.completed_tasks()] == [second.id]
    # 落盘后父子关系不变
    assert TaskStore(path).get(first.id).parent_id == parent.id


def test_load_promotes_child_of_completed_parent(tmp_path):
    path = tmp_path / "tasks.json"
    path.write_text(json.dumps([
        {"id": "p", "text": "父", "completed": True},
        {"id": "c", "text": "子", "parent_id": "p"},
        {"id": "x", "text": "孤儿", "parent_id": "missing"},
    ]), encoding="utf-8")

    store = TaskStore(path)

    assert store.get("c").parent_id is None
    assert store.get("x").parent_id is None


def test_load_drops_third_level(tmp_path):
    path = tmp_path / "tasks.json"
    path.write_text(json.dumps([
        {"id": "a", "text": "一"},
        {"id": "b", "text": "二", "parent_id": "a"},
        {"id": "c", "text": "三", "parent_id": "b"},
    ]), encoding="utf-8")

    store = TaskStore(path)

    assert store.get("c").parent_id is None


def test_apply_tree_layout_derives_parents_from_levels(tmp_path):
    path = tmp_path / "tasks.json"
    store = TaskStore(path)
    first = store.add("第一")
    second = store.add("第二")
    third = store.add("第三")

    assert store.apply_tree_layout([
        (second.id, 0),
        (first.id, 1),
        (third.id, 1),
    ]) is True

    assert second.parent_id is None
    assert first.parent_id == second.id
    assert third.parent_id == second.id
    assert [t.id for t in store.ordered_active()] == [
        second.id, first.id, third.id,
    ]
    assert [t.id for t in TaskStore(path).ordered_active()] == [
        second.id, first.id, third.id,
    ]


def test_apply_tree_layout_rejects_unknown_ids(tmp_path):
    store = TaskStore(tmp_path / "tasks.json")
    first = store.add("第一")
    assert store.apply_tree_layout([(first.id, 0), ("ghost", 0)]) is False


def test_apply_tree_layout_clears_stale_collapse(tmp_path):
    store = TaskStore(tmp_path / "tasks.json")
    parent, first, second = _group(store)
    store.toggle_collapse(parent.id)
    assert parent.collapsed is True

    # 子项全部移走,父项不再是父项,折叠标记应失效
    store.apply_tree_layout([
        (parent.id, 0), (first.id, 0), (second.id, 0),
    ])

    assert parent.collapsed is False


def test_old_json_without_parent_id_still_loads(tmp_path):
    path = tmp_path / "tasks.json"
    path.write_text(json.dumps([
        {"id": "old", "text": "旧任务", "created_at": "2025-01-01T00:00:00"},
    ]), encoding="utf-8")

    store = TaskStore(path)
    assert store.tasks[0].parent_id is None
    assert store.tasks[0].collapsed is False


def test_apply_tree_layout_keeps_parents_at_top_level(tmp_path):
    """带着子项的行不会被排成子项,否则会冒出第三层。"""
    store = TaskStore(tmp_path / "tasks.json")
    parent, first, second = _group(store)
    other = store.add("另一个")

    store.apply_tree_layout([
        (other.id, 0), (parent.id, 1), (first.id, 1), (second.id, 1),
    ])

    assert parent.parent_id is None
    assert first.parent_id == parent.id
    assert store.get(first.id).level == 1


def test_history_child_keeps_parent_link_after_reload(tmp_path):
    """历史项要能一直标出上级,重启后不能把这条线索洗掉。"""
    path = tmp_path / "tasks.json"
    store = TaskStore(path)
    parent, first, second = _group(store)

    store.complete(first.id)     # 子项先单独完成
    store.complete(parent.id)    # 之后整组完成

    loaded = TaskStore(path)
    assert loaded.get(first.id).parent_id == parent.id
    assert loaded.get(second.id).parent_id == parent.id

    # 但活跃子项挂在不可见的父项下仍要被提升,否则列表里根本看不到它
    orphan = TaskStore(tmp_path / "other.json")
    p = orphan.add("父项")
    c = orphan.add("子项", parent_id=p.id)
    orphan.complete(p.id)
    c.completed = False          # 人为造出"父项已完成、子项还活跃"
    c.completed_at = None
    orphan.save()

    reloaded = TaskStore(tmp_path / "other.json")
    assert reloaded.get(c.id).parent_id is None


def test_completed_entries_list_every_task_with_parent_name(tmp_path):
    """已完成面板逐条列出;子项标出上级,并说明恢复时要带上父项。"""
    store = TaskStore(tmp_path / "tasks.json")
    parent, first, second = _group(store)

    store.complete(parent.id)

    entries = store.completed_entries()
    assert [task.id for task, _, _ in entries] == [parent.id, first.id, second.id]
    meta = {
        task.id: (parent_text, with_parent)
        for task, parent_text, with_parent in entries
    }
    assert meta[parent.id] == ("", False)
    assert meta[first.id] == ("本周", True)


def test_restoring_child_brings_parent_back(tmp_path):
    """点子项恢复:父项作为容器一起回来,兄弟项留在已完成里。"""
    store = TaskStore(tmp_path / "tasks.json")
    parent, first, second = _group(store)
    store.complete(parent.id)

    store.restore(first.id)

    assert [t.id for t in store.ordered_active()] == [parent.id, first.id]
    assert store.get(first.id).parent_id == parent.id
    assert [t.id for t in store.completed_tasks()] == [second.id]


def test_restoring_child_of_deleted_parent_brings_parent_back(tmp_path):
    store = TaskStore(tmp_path / "tasks.json")
    parent, first, second = _group(store)
    store.delete(parent.id)

    store.restore(first.id)

    assert store.get(parent.id).deleted is False
    assert store.get(first.id).parent_id == parent.id
    assert [t.id for t in store.ordered_active()] == [parent.id, first.id]


def test_restoring_child_expands_collapsed_parent(tmp_path):
    """父项若处在折叠态,恢复子项后要展开,否则新回来的行根本看不见。"""
    store = TaskStore(tmp_path / "tasks.json")
    parent, first, second = _group(store)
    store.toggle_collapse(parent.id)
    store.complete(parent.id)

    store.restore(first.id)

    assert parent.collapsed is False
    assert first.id in [t.id for t in store.visible_active()]

def test_restore_many_brings_parent_and_keeps_link(tmp_path):
    """批量恢复子项时把上级一并带回;数组里子项排在父项前面也不会被提升成顶层。"""
    store = TaskStore(tmp_path / "tasks.json")
    parent, first, second = _group(store)
    store.complete(parent.id)

    # 人为把子项排到父项前面,模拟恢复/拖拽之后数组顺序被打乱
    store.tasks = [first, second, parent]
    store.save()

    restored = store.restore_many([first.id])

    assert {t.id for t in restored} == {parent.id, first.id}
    assert store.get(first.id).parent_id == parent.id
    assert [t.id for t in store.ordered_active()] == [parent.id, first.id]
    # 兄弟项没被选中,继续留在已完成里
    assert [t.id for t in store.completed_tasks()] == [second.id]


def test_restore_parent_keeps_previously_deleted_child_deleted(tmp_path):
    """完成前先被单独删除的子项:恢复父项不能把它复活。"""
    store = TaskStore(tmp_path / "tasks.json")
    parent, first, second = _group(store)
    store.delete(first.id)
    store.complete(parent.id)

    store.restore(parent.id)

    assert store.get(first.id).deleted is True
    assert store.get(first.id).completed is False
    assert first.id not in [t.id for t in store.active_tasks()]
    assert {t.id for t in store.active_tasks()} == {parent.id, second.id}


def test_restore_parent_keeps_child_deleted_from_completed_deleted(tmp_path):
    """先单独完成、后来又在已完成栏删除的子项:恢复父项也不能把它复活。"""
    store = TaskStore(tmp_path / "tasks.json")
    parent, first, second = _group(store)
    store.complete(first.id)
    store.delete(first.id)
    store.complete(parent.id)

    store.restore(parent.id)

    assert store.get(first.id).deleted is True
    assert {t.id for t in store.active_tasks()} == {parent.id, second.id}


def test_restore_many_restores_selected_and_parents_only(tmp_path):
    """历史窗口按勾选恢复:只带回勾选项与必要上级,不顺手带回未勾选的子项。"""
    store = TaskStore(tmp_path / "tasks.json")
    parent, first, second = _group(store)
    store.complete(first.id)          # 更早单独完成
    store.complete(parent.id)         # 父项和 second 同批完成

    store.restore_many([parent.id])
    assert {t.id for t in store.active_tasks()} == {parent.id}

    store.restore_many([second.id])
    assert {t.id for t in store.active_tasks()} == {parent.id, second.id}
    assert store.get(first.id).completed is True


def test_load_skips_invalid_field_types_and_duplicate_ids(tmp_path):
    """合法 JSON 但字段类型坏(null text 等)的记录不能带进运行期把启动弄崩。"""
    import json

    p = tmp_path / "tasks.json"
    p.write_text(json.dumps([
        {"id": "good1", "text": "好任务"},
        {"id": "bad-null", "text": None},
        {"id": "bad-int", "text": 123},
        {"id": None, "text": "空id"},
        {"id": "", "text": "空字符串id"},
        {"id": "good1", "text": "重复id"},
        "纯字符串不是对象",
        {"id": "bad-parent", "text": "坏parent", "parent_id": 123},
        {"id": "good2", "text": "另一条好任务"},
    ], ensure_ascii=False), encoding="utf-8")

    store = TaskStore(p)
    assert [t.id for t in store.tasks] == ["good1", "good2"]
    assert all(isinstance(t.text, str) and t.text.strip() for t in store.tasks)


def test_save_failure_reports_via_callback_without_raising(tmp_path, monkeypatch):
    """写盘 OSError 不向上抛穿 Qt 槽函数,改走回调并在下次成功保存后复位。"""
    import sticky_tasks.task_store as ts

    real_write = ts.atomic_write_text
    store = TaskStore(tmp_path / "tasks.json")
    events = []
    store.on_save_error = events.append

    def broken_write(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(ts, "atomic_write_text", broken_write)
    store.add("存不下")  # 不应抛异常
    assert store.save_error is not None and "disk full" in store.save_error
    assert events == [store.save_error]

    monkeypatch.setattr(ts, "atomic_write_text", real_write)
    store.save()
    assert store.save_error is None
    assert events[-1] is None


def test_delete_active_parent_keeps_previously_completed_child_untouched(tmp_path):
    """删除活跃父项时,更早单独完成的子项留在已完成栏,恢复父项也不会把它复活成待办。"""
    path = tmp_path / "tasks.json"
    store = TaskStore(path)
    parent, first, second = _group(store)
    store.complete(first.id)  # first 比父项更早单独完成
    old_completed_at = first.completed_at

    store.delete(parent.id)

    assert first.deleted is False and first.deleted_at is None
    assert first.completed is True and first.completed_at == old_completed_at
    assert store.get(first.id) in store.completed_tasks()
    assert {t.id for t in store.history_tasks() if t.deleted} == {parent.id, second.id}

    store.restore(parent.id)

    assert {t.id for t in store.active_tasks()} == {parent.id, second.id}
    assert first.completed is True and first.deleted is False


def test_permanent_delete_cascade_false_only_removes_selected(tmp_path):
    """cascade=False 只永久删指定 id,不动未选中的子项(历史窗口按勾选删除用)。"""
    store = TaskStore(tmp_path / "tasks.json")
    parent = store.add("父")
    child = store.add("子", parent_id=parent.id)
    store.delete(child.id)
    store.delete(parent.id)

    removed = store.permanent_delete([parent.id], cascade=False)

    assert [t.id for t in removed] == [parent.id]
    assert store.get(parent.id) is None
    assert store.get(child.id) is not None and child.deleted is True


def test_load_skips_bad_timestamp_and_bool_field_types(tmp_path):
    """时间戳为数字/列表、布尔位为字符串的记录整条跳过,不污染 completed/history 排序。"""
    path = tmp_path / "tasks.json"
    path.write_text(json.dumps([
        {"id": "good-done", "text": "好完成", "completed": True,
         "completed_at": "2026-01-02T10:00:00"},
        {"id": "good-del", "text": "好删除", "deleted": True,
         "deleted_at": "2026-01-02T11:00:00"},
        {"id": "bad-ca", "text": "坏created", "completed": True, "created_at": 123},
        {"id": "bad-com", "text": "坏completed_at", "completed": True, "completed_at": 456},
        {"id": "bad-del-at", "text": "坏deleted_at", "deleted": True, "deleted_at": ["x"]},
        {"id": "bad-completed-bool", "text": "假布尔", "completed": "false"},
        {"id": "bad-deleted-bool", "text": "假删除布尔", "deleted": 1},
        {"id": "bad-collapsed", "text": "坏折叠", "collapsed": "true"},
        {"id": "good-top", "text": "活跃"},
    ], ensure_ascii=False), encoding="utf-8")

    store = TaskStore(path)

    assert {t.id for t in store.tasks} == {"good-done", "good-del", "good-top"}
    assert [t.id for t in store.completed_tasks()] == ["good-done"]
    assert {t.id for t in store.history_tasks()} == {"good-done", "good-del"}


def test_normalize_breaks_mutual_and_three_node_parent_cycles(tmp_path):
    """A↔B 互指、A→B→C→A 三节点环在加载时拆成合法两层树,不留无父的伪子项或隐藏行。"""
    path = tmp_path / "tasks.json"
    path.write_text(json.dumps([
        {"id": "A", "text": "A", "parent_id": "B"},
        {"id": "B", "text": "B", "parent_id": "A"},
        {"id": "C", "text": "C", "parent_id": "D"},
        {"id": "D", "text": "D", "parent_id": "E"},
        {"id": "E", "text": "E", "parent_id": "C"},
    ], ensure_ascii=False), encoding="utf-8")

    store = TaskStore(path)

    assert {t.id for t in store.ordered_active()} == {"A", "B", "C", "D", "E"}
    assert len(store.ordered_active()) == 5
    for task in store.tasks:
        assert task.parent_id != task.id
        # 父链最多走一步就必须到顶层:不存在环,也不存在第三层
        if task.parent_id:
            parent = store.get(task.parent_id)
            assert parent is not None and parent.id != task.id
            assert parent.parent_id is None


def test_unparent_promotes_child_to_top_after_group_and_persists(tmp_path):
    """unparent 把子项提到顶层并紧跟在原分组后面,写盘后重开顺序不变。"""
    path = tmp_path / "tasks.json"
    store = TaskStore(path)
    first = store.add("前任务")
    parent = store.add("父组")
    c1 = store.add("子1", parent_id=parent.id)
    c2 = store.add("子2", parent_id=parent.id)
    second = store.add("后任务")

    result = store.unparent(c1.id)

    assert result is c1
    assert c1.parent_id is None and c1.level == 0
    assert [t.id for t in store.ordered_active()] == [
        first.id, parent.id, c2.id, c1.id, second.id,
    ]
    assert [t.id for t in TaskStore(path).ordered_active()] == [
        first.id, parent.id, c2.id, c1.id, second.id,
    ]


def test_unparent_ignores_top_level_and_clears_old_parent_stale_collapse(tmp_path):
    """顶层任务调用 unparent 是空操作;独子移出后旧父项残留的 collapsed 要清掉。"""
    store = TaskStore(tmp_path / "tasks.json")
    top = store.add("顶层")
    assert store.unparent(top.id) is top and top.parent_id is None
    assert store.unparent("missing") is None

    parent = store.add("父")
    child = store.add("独子", parent_id=parent.id)
    # 手动构造残留 collapsed(正常折叠至少有一个活跃子项)
    parent.collapsed = True
    store.unparent(child.id)
    assert parent.collapsed is False
    assert child.parent_id is None
    assert [t.id for t in store.ordered_active()] == [top.id, parent.id, child.id]
