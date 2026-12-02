import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Assignment, Exclusion, Member, MessageLog


def make_member(n: int, **overrides: object) -> Member:
    data: dict[str, object] = {
        "name": f"Pessoa {n}",
        "phone": f"1191234{n:04d}",
        "gift_ideas": "livro",
        "join_token": f"join-{n}",
    }
    data.update(overrides)
    return Member(**data)


def test_member_defaults(db: Session) -> None:
    member = make_member(1)
    db.add(member)
    db.commit()
    assert member.status == "presented"
    assert member.created_at is not None
    assert member.draw_token is None


def test_member_rejects_invalid_status(db: Session) -> None:
    db.add(make_member(1, status="inventado"))
    with pytest.raises(IntegrityError):
        db.commit()


def test_member_phone_is_unique(db: Session) -> None:
    db.add_all([make_member(1), make_member(2, phone=make_member(1).phone)])
    with pytest.raises(IntegrityError):
        db.commit()


def test_assignment_rejects_self_draw(db: Session) -> None:
    member = make_member(1)
    db.add(member)
    db.commit()
    db.add(Assignment(giver_id=member.id, receiver_id=member.id))
    with pytest.raises(IntegrityError):
        db.commit()


def test_assignment_receiver_is_unique(db: Session) -> None:
    a, b, c = make_member(1), make_member(2), make_member(3)
    db.add_all([a, b, c])
    db.commit()
    db.add_all(
        [Assignment(giver_id=a.id, receiver_id=c.id), Assignment(giver_id=b.id, receiver_id=c.id)]
    )
    with pytest.raises(IntegrityError):
        db.commit()


def test_deleting_member_cascades_to_exclusions_and_logs(db: Session) -> None:
    a, b = make_member(1), make_member(2)
    db.add_all([a, b])
    db.commit()
    db.add_all(
        [
            Exclusion(member_id=a.id, excluded_member_id=b.id),
            MessageLog(member_id=a.id, kind="join_confirmation"),
        ]
    )
    db.commit()

    db.delete(b)
    db.commit()

    assert db.query(Exclusion).count() == 0
    db.delete(a)
    db.commit()
    assert db.query(MessageLog).count() == 0


def test_message_log_rejects_invalid_kind(db: Session) -> None:
    member = make_member(1)
    db.add(member)
    db.commit()
    db.add(MessageLog(member_id=member.id, kind="spam"))
    with pytest.raises(IntegrityError):
        db.commit()
