from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import and_, or_
from typing import List, Optional
from datetime import datetime, timedelta
from app.core.database import get_db
from app.models.models import Inventory, SKU, WarehouseArea, StockLog, User
from app.schemas.schemas import InventoryOut, InventoryMove, StockLogOut, StockLogPage
from app.routers.auth import get_current_user, require_role

router = APIRouter()

@router.get("", response_model=List[InventoryOut])
def list_inventory(
    skip: int = 0, limit: int = 100,
    sku_id: Optional[int] = None,
    location_id: Optional[int] = None,
    batch_no: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user)
):
    q = db.query(Inventory)
    if sku_id:
        q = q.filter(Inventory.sku_id == sku_id)
    if location_id:
        q = q.filter(Inventory.location_id == location_id)
    if batch_no:
        q = q.filter(Inventory.batch_no.contains(batch_no))
    return q.offset(skip).limit(limit).all()

@router.post("/move")
def move_inventory(data: InventoryMove, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    inv = db.query(Inventory).filter(
        Inventory.sku_id == data.sku_id,
        Inventory.location_id == data.from_location_id,
        Inventory.batch_no == data.batch_no,
        Inventory.available_qty >= data.qty,
    ).first()
    if not inv:
        raise HTTPException(status_code=400, detail="库存不足或批次不存在")

    now = datetime.now()
    count = db.query(StockLog).filter(
        StockLog.biz_type.in_(["move_out", "move_in"]),
        StockLog.created_at >= now.replace(hour=0, minute=0, second=0),
    ).count()
    move_no = f"YK{now.strftime('%Y%m%d')}{str(count // 2 + 1).zfill(4)}"

    before_src = inv.quantity
    inv.quantity -= data.qty
    inv.available_qty -= data.qty

    dest = db.query(Inventory).filter(
        Inventory.sku_id == data.sku_id,
        Inventory.location_id == data.to_location_id,
        Inventory.batch_no == data.batch_no,
    ).first()
    if dest:
        before_dest = dest.quantity
        dest.quantity += data.qty
        dest.available_qty += data.qty
    else:
        before_dest = 0
        dest = Inventory(
            sku_id=data.sku_id,
            location_id=data.to_location_id,
            batch_no=data.batch_no,
            quantity=data.qty,
            available_qty=data.qty,
            production_date=inv.production_date,
            expiry_date=inv.expiry_date,
        )
        db.add(dest)

    db.add(StockLog(
        sku_id=data.sku_id, location_id=data.from_location_id, batch_no=data.batch_no,
        change_qty=-data.qty, before_qty=before_src, after_qty=before_src - data.qty,
        biz_type="move_out", biz_no=move_no, operator_id=current_user.id,
    ))
    db.add(StockLog(
        sku_id=data.sku_id, location_id=data.to_location_id, batch_no=data.batch_no,
        change_qty=data.qty, before_qty=before_dest, after_qty=before_dest + data.qty,
        biz_type="move_in", biz_no=move_no, operator_id=current_user.id,
    ))
    db.commit()
    return {"message": "移库完成"}

@router.get("/logs", response_model=StockLogPage)
def get_logs(
    cursor_id: Optional[int] = Query(None, description="锚点记录的id，首次不传"),
    cursor_time: Optional[datetime] = Query(None, description="锚点记录的时间，与cursor_id配套使用"),
    scan_dir: str = Query("older", pattern="^(older|newer)$", description="翻页方向：older往更早翻，newer往更新翻"),
    limit: int = Query(20, ge=1, le=100),
    sku_id: Optional[int] = None,
    location_id: Optional[int] = None,
    batch_no: Optional[str] = None,
    biz_type: Optional[str] = None,
    operator_id: Optional[int] = None,
    biz_no: Optional[str] = None,
    start_time: Optional[datetime] = None,
    end_time: Optional[datetime] = None,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    q = db.query(StockLog).options(
        joinedload(StockLog.sku),
        joinedload(StockLog.location),
        joinedload(StockLog.operator),
    )

    if cursor_id is not None and cursor_time is not None:
        if scan_dir == "older":
            q = q.filter(
                or_(
                    StockLog.created_at < cursor_time,
                    and_(StockLog.created_at == cursor_time, StockLog.id < cursor_id),
                )
            )
        else:
            q = q.filter(
                or_(
                    StockLog.created_at > cursor_time,
                    and_(StockLog.created_at == cursor_time, StockLog.id > cursor_id),
                )
            )

    if sku_id is not None:
        q = q.filter(StockLog.sku_id == sku_id)
    if location_id is not None:
        q = q.filter(StockLog.location_id == location_id)
    if batch_no:
        q = q.filter(StockLog.batch_no.contains(batch_no))
    if biz_type:
        q = q.filter(StockLog.biz_type == biz_type)
    if operator_id is not None:
        q = q.filter(StockLog.operator_id == operator_id)
    if biz_no:
        q = q.filter(StockLog.biz_no.contains(biz_no))
    if start_time:
        q = q.filter(StockLog.created_at >= start_time)
    if end_time:
        q = q.filter(StockLog.created_at <= end_time)

    if scan_dir == "older":
        rows = q.order_by(StockLog.created_at.desc(), StockLog.id.desc()).limit(limit + 1).all()
        has_more = len(rows) > limit
        items = rows[:limit]
        next_cursor_id = items[-1].id if has_more and items else None
        next_cursor_time = items[-1].created_at if has_more and items else None
    else:
        rows = q.order_by(StockLog.created_at.asc(), StockLog.id.asc()).limit(limit + 1).all()
        has_more = len(rows) > limit
        raw_items = rows[:limit]
        items = list(reversed(raw_items))
        next_cursor_id = items[0].id if has_more and items else None
        next_cursor_time = items[0].created_at if has_more and items else None

    return StockLogPage(
        items=items,
        next_cursor_id=next_cursor_id,
        next_cursor_time=next_cursor_time,
        has_more=has_more,
    )

@router.get("/log-operators")
def log_operators(db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    from sqlalchemy import func as sa_func
    rows = db.query(User).filter(User.is_active == True).all()
    return [{"id": u.id, "real_name": u.real_name, "username": u.username} for u in rows]

@router.get("/expiry-warning")
def expiry_warning(db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    warn_date = datetime.now() + timedelta(days=7)
    return db.query(Inventory).filter(
        Inventory.expiry_date <= warn_date,
        Inventory.expiry_date >= datetime.now(),
        Inventory.quantity > 0,
    ).order_by(Inventory.expiry_date.asc()).all()

@router.get("/low-stock")
def low_stock(threshold: int = 10, db: Session = Depends(get_db), current_user=Depends(get_current_user)):
    from sqlalchemy import func
    rows = db.query(
        Inventory.sku_id,
        func.sum(Inventory.available_qty).label("total_avail")
    ).group_by(Inventory.sku_id).having(func.sum(Inventory.available_qty) < threshold).all()
    return [
        {
            "sku_id": r.sku_id,
            "sku": db.query(SKU).filter(SKU.id == r.sku_id).first(),
            "total_available": int(r.total_avail),
        }
        for r in rows
    ]
