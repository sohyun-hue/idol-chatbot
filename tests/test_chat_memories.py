from app.core.database import connect_db


def test_model_only_receives_memories_for_current_fan_and_idol(client, headers, fake_agent):
    with connect_db() as connection:
        connection.executemany(
            "INSERT INTO memories (user_number, idol_number, content) VALUES (?, ?, ?)",
            [(101, 1, "내 메모"), (102, 1, "다른 팬 메모"), (101, 2, "다른 아이돌 메모")],
        )
        connection.commit()
    response = client.post("/idols/1/messages", headers=headers(), json={"message": "오늘 면접이야"})
    assert response.status_code == 200
    assert len(fake_agent.calls) == 1
    memories = fake_agent.calls[0]["context"].memories
    assert [item["content"] for item in memories] == ["내 메모"]
