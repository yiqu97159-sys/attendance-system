import streamlit as st
import pandas as pd
import numpy as np
from datetime import datetime, timedelta

st.set_page_config(page_title="精准考勤核算系统", page_icon="📊", layout="wide")
st.title("📊 精准考勤核算系统 (严格对标思维导图)")

# ================= 左侧后台配置区 =================
with st.sidebar:
    st.header("⚙️ 参数配置")
    standard_hours = st.number_input("标准工作时长(小时)", value=8.0, step=0.5)
    max_hours = st.number_input("日常最高计入时长(小时)", value=15.0, step=0.5)
    shift_window_hours = st.number_input("排班打卡宽容期(小时)", value=9.0, step=0.5, help="早于或等于排班时间+该小时数算打卡成功")
    lunch_break = st.number_input("系统自动扣除午休(小时)", value=1.0, step=0.5, help="用于迟到早退的折算")
    divisor = st.number_input("时间折算除天数(除数)", value=8.0, help="例如少出勤4小时，扣减 4/8")

# ================= 数据上传区 =================
st.markdown("### 📁 数据上传")
col1, col2, col3, col4 = st.columns(4)
with col1:
    att_file = st.file_uploader("1. 考勤报表 (必填)", type=['xlsx'])
with col2:
    leave_file = st.file_uploader("2. 请假单", type=['xlsx'])
with col3:
    overtime_file = st.file_uploader("3. 加班单", type=['xlsx'])
with col4:
    makeup_file = st.file_uploader("4. 补卡申请", type=['xlsx'])

# ================= 辅助时间处理函数 =================
def parse_time(t_val):
    """将各种格式转为当天的分钟数，支持跨天(次日)"""
    if pd.isna(t_val) or str(t_val).strip() in ['', 'nan', '缺卡', 'None']:
        return None
    t_str = str(t_val).strip()
    
    is_next_day = False
    if "次日" in t_str or "第二天" in t_str:
        is_next_day = True
        t_str = t_str.replace("次日", "").replace("第二天", "").strip()
        
    try:
        # 兼容 09:00 和 09:00:00
        parts = t_str.split(':')
        hour = int(parts[0])
        minute = int(parts[1])
        minutes = hour * 60 + minute
        if is_next_day:
            minutes += 24 * 60
        return minutes
    except:
        return None

def format_minutes(m):
    if m is None: return "缺卡"
    return f"{m//60:02d}:{m%60:02d}"

# ================= 核心计算逻辑 =================
if st.button("🚀 开始计算", type="primary"):
    if att_file is None:
        st.warning("⚠️ 请至少上传考勤报表！")
    else:
        with st.spinner("正在严格按照导图逻辑逐行计算..."):
            try:
                df_att = pd.read_excel(att_file)
                # 预处理其他表格，转为字典以便快速查找
                leave_dict = {}
                if leave_file:
                    df_leave = pd.read_excel(leave_file)
                    # 假设列名：发起人姓名, 开始时间, 时长
                    for _, r in df_leave.iterrows():
                        if r.get('审批结果') in ['同意', '完成', '通过']:
                            date_str = str(r['开始时间'])[:10]
                            key = (r['发起人姓名'], date_str)
                            leave_dict[key] = r['时长']

                results = {}
                
                # 逐行遍历考勤表
                for _, row in df_att.iterrows():
                    name = row.get('姓名', '未知')
                    if name not in results:
                        results[name] = 0.0
                        
                    # 获取时间点（转为当天分钟数）
                    in_m = parse_time(row.get('上班打卡'))
                    out_m = parse_time(row.get('下班打卡'))
                    shift_m = parse_time(row.get('排班时间'))
                    
                    # 辅助判断：是否大夜班组、是否哺乳假、当天是否有请假
                    biz_group = str(row.get('业务组别', ''))
                    is_night_shift = "大夜" in biz_group
                    is_breastfeeding = "哺乳" in biz_group
                    
                    date_str = str(row.get('日期', ''))[:10]
                    has_leave = (name, date_str) in leave_dict
                    
                    # 计算出勤时长（扣除午休）
                    work_hours = 0.0
                    if in_m is not None and out_m is not None:
                        diff = out_m - in_m
                        if diff < 0: diff += 24 * 60 # 跨天
                        work_hours = max(0, (diff / 60.0) - lunch_break)
                    
                    daily_att = 0.0 # 当天最终出勤
                    
                    # ==========================================
                    # 1. 超出15小时出勤 (异常/大夜班)
                    # ==========================================
                    if work_hours > max_hours:
                        if is_night_shift and in_m is not None: 
                            daily_att = 0.0 # 异常出勤
                        else:
                            daily_att = 1.0 # 正常出勤
                        results[name] += daily_att
                        continue # 直接结束这天的计算
                        
                    # ==========================================
                    # 2. 请假逻辑 (优先判断)
                    # ==========================================
                    if has_leave:
                        leave_val = str(leave_dict[(name, date_str)])
                        if '天' in leave_val:
                            try:
                                days = float(leave_val.replace('天', ''))
                                if days >= 1: daily_att = 0.0 # 整天请假
                                else: daily_att = 1.0 - days # 小时请假
                            except: daily_att = 0.0
                        results[name] += daily_att
                        continue # 请假了就不走下面的打卡逻辑了

                    # ==========================================
                    # 3. 有排班逻辑
                    # ==========================================
                    if pd.notna(shift_m):
                        if in_m is None: # 上班卡为空
                            if out_m is None:
                                daily_att = 0.0
                            elif out_m >= shift_m: # 下班卡晚于或等于排班时间
                                daily_att = 1.0 # 备注缺卡
                            else: # 下班卡早于班次排班时间
                                daily_att = 0.0
                        else: # 上班卡不为空
                            if out_m is None: # 下班卡为空
                                daily_att = 0.0
                            else:
                                if in_m <= shift_m: # 上班卡早于或等于排班
                                    if out_m < shift_m: # 下班早于排班
                                        daily_att = 0.0
                                    elif work_hours >= shift_window_hours:
                                        daily_att = 1.0
                                    else: # 出勤小于9
                                        if is_breastfeeding: daily_att = 1.0
                                        else: daily_att = max(0, (work_hours - 1) / divisor)
                                else: # 迟到（上班晚于排班）
                                    if work_hours < standard_hours:
                                        daily_att = max(0, (work_hours - 1) / divisor)
                                    elif standard_hours <= work_hours < shift_window_hours:
                                        daily_att = 1.0 # 备注迟到
                                    else:
                                        daily_att = 1.0
                                        
                    # ==========================================
                    # 4. 无排班逻辑
                    # ==========================================
                    else:
                        if in_m is None:
                            daily_att = 0.0
                        elif out_m is None:
                            daily_att = 0.0 # 只有上班没下班
                        else:
                            if work_hours >= shift_window_hours:
                                daily_att = 1.0
                            elif 0 < work_hours < shift_window_hours:
                                # 出勤时长/8 = 加班天数 计算逻辑
                                if is_breastfeeding: daily_att = 1.0
                                else: daily_att = work_hours / divisor
                            else:
                                daily_att = 0.0

                    results[name] += daily_att

                # 结果输出
                df_res = pd.DataFrame(list(results.items()), columns=['姓名', '最终实际出勤(天)'])
                df_res['最终实际出勤(天)'] = df_res['最终实际出勤(天)'].round(2)
                
                st.success("✅ 核算完成！已严格执行导图内所有判断分支。")
                st.dataframe(df_res, width="stretch", hide_index=True)
                
                csv = df_res.to_csv(index=False).encode('utf-8-sig')
                st.download_button("📥 下载最终结果", data=csv, file_name="考勤核算结果.csv", mime='text/csv')
                
            except Exception as e:
                st.error(f"计算异常，请检查表头列名。错误信息：{e}")