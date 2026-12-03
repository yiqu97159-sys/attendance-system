import streamlit as st
import pandas as pd
import numpy as np
from datetime import datetime

st.set_page_config(page_title="精准考勤核算", page_icon="📊", layout="wide")
st.title("📊 精准考勤核算系统 (横向报表专版)")

# ================= 左侧参数配置区 =================
with st.sidebar:
    st.header("⚙️ 规则与参数配置")
    standard_hours = st.number_input("标准工作时长(小时)", value=8.0, step=0.5)
    max_hours = st.number_input("异常时长上限(小时)", value=15.0, step=0.5)
    early_late_divisor = st.number_input("迟到早退扣除除数", value=8.0, help="导图：少出勤小时/8")
    lunch_break = st.number_input("系统自动扣除午休(小时)", value=1.0, step=0.5)
    
    st.subheader("排班设置")
    default_shift = st.text_input("默认排班时间 (HH:MM)", value="09:00", help="用于判断迟到/早退")
    shift_window_hours = st.number_input("排班打卡宽容期(小时)", value=9.0, step=0.5)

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

# ================= 辅助函数 =================
def parse_time(t_val):
    """将打卡单元格（如 '09:00 <br> 18:00'）转为时间点列表"""
    if pd.isna(t_val) or str(t_val).strip() in ['', 'nan', '缺卡', 'None']:
        return None, None
    
    t_str = str(t_val).strip()
    t_str = t_str.replace('<br>', '\n').replace(' ', '\n')
    parts = [p for p in t_str.split('\n') if p.strip() != '']
    
    times = []
    for p in parts:
        p = p.replace('外勤', '').strip()
        if p:
            try:
                parts_time = p.split(':')
                if len(parts_time) >= 2:
                    times.append(int(parts_time[0]) * 60 + int(parts_time[1]))
            except:
                pass
                
    if len(times) >= 2:
        return times[0], times[1]
    elif len(times) == 1:
        return times[0], None
    return None, None

def get_hours_diff(start_min, end_min):
    if start_min is None or end_min is None:
        return 0.0
    if end_min < start_min:
        end_min += 24 * 60
    return (end_min - start_min) / 60.0

# ================= 核心计算逻辑 =================
if st.button("🚀 开始计算", type="primary"):
    if att_file is None:
        st.warning("⚠️ 请务必上传考勤报表！")
    else:
        with st.spinner("正在逐行逐列深度解析并综合各项数据..."):
            try:
                # 1. 读取横向考勤表 (注意：header=2，因为表头在第3行)
                df_att = pd.read_excel(att_file, header=2)
                
                # 获取日期列 (从 G列 '打卡时间' 之后开始)
                date_cols = df_att.columns[6:]
                
                # 2. 预处理请假单
                leave_dict = {}
                if leave_file:
                    df_leave = pd.read_excel(leave_file)
                    for _, r in df_leave.iterrows():
                        if r.get('审批结果') in ['同意', '完成', '通过']:
                            date_str = str(r['开始时间'])[:10]
                            leave_dict[(r['发起人姓名'], date_str)] = str(r['时长'])

                # 3. 预处理补卡单
                makeup_dict = {}
                if makeup_file:
                    df_makeup = pd.read_excel(makeup_file)
                    for _, r in df_makeup.iterrows():
                        if r.get('审批结果') in ['同意', '完成', '通过']:
                            date_str = str(r['补卡时间'])[:10]
                            makeup_dict[(r['发起人姓名'], date_str)] = 1.0

                # 4. 预处理加班单
                overtime_dict = {}
                if overtime_file:
                    df_ot = pd.read_excel(overtime_file)
                    for _, r in df_ot.iterrows():
                        if r.get('审批结果') in ['同意', '完成', '通过']:
                            date_str = str(r['开始时间'])[:10]
                            val = str(r['时长'])
                            if '小时' in val:
                                try: overtime_dict[(r['发起人姓名'], date_str)] = float(val.replace('小时', '')) / 8.0
                                except: pass

                results = {}
                default_shift_min = int(default_shift.split(':')[0]) * 60 + int(default_shift.split(':')[1])
                
                # 遍历员工
                for index, row in df_att.iterrows():
                    name = row.get('姓名')
                    if pd.isna(name) or str(name).strip() == '':
                        continue
                        
                    biz_group = str(row.get('部门', ''))
                    is_night_shift = "大夜" in biz_group
                    is_breastfeeding = "哺乳" in biz_group
                    
                    total_attendance = 0.0
                    
                    # 遍历该月每一天
                    for day_col in date_cols:
                        if str(day_col).strip() in ['六', '日', 'nan', '']:
                            continue
                            
                        # 构造日期字符串 (假设固定为11月)
                        date_str = f"2026-11-{str(day_col).zfill(2)}"
                        val = row[day_col]
                        in_m, out_m = parse_time(val)
                        
                        # 情况A：补卡直接算1天
                        if (name, date_str) in makeup_dict:
                            total_attendance += 1.0
                            continue
                            
                        if in_m is None and out_m is None:
                            continue

                        work_hours = 0.0
                        if in_m is not None and out_m is not None:
                            work_hours = max(0, get_hours_diff(in_m, out_m) - lunch_break)
                            
                        daily_att = 0.0
                        
                        # 1. 超过15小时异常
                        if work_hours > max_hours:
                            if is_night_shift and in_m is not None: daily_att = 0.0
                            else: daily_att = 1.0
                            total_attendance += daily_att
                            continue
                            
                        # 2. 请假逻辑
                        if (name, date_str) in leave_dict:
                            leave_val = str(leave_dict[(name, date_str)])
                            if '天' in leave_val:
                                try:
                                    days = float(leave_val.replace('天', ''))
                                    if days >= 1: daily_att = 0.0
                                    else: daily_att = 1.0 - days
                                except: daily_att = 0.0
                            total_attendance += daily_att
                            continue

                        # 3. 有排班逻辑 (默认09:00)
                        if in_m is None:
                            if out_m is not None and out_m >= default_shift_min + 60: daily_att = 1.0
                            else: daily_att = 0.0
                        elif out_m is None:
                            daily_att = 0.0
                        else:
                            if in_m <= default_shift_min:
                                if out_m < default_shift_min: daily_att = 0.0
                                elif work_hours >= shift_window_hours: daily_att = 1.0
                                else:
                                    if is_breastfeeding: daily_att = 1.0
                                    else: daily_att = max(0, (work_hours - 1) / early_late_divisor)
                            else:
                                if work_hours < standard_hours: daily_att = max(0, (work_hours - 1) / early_late_divisor)
                                else: daily_att = 1.0
                                    
                        total_attendance += daily_att
                        
                    # 加上当月的加班折算天数
                    if overtime_file:
                        for (ot_name, ot_date), ot_days in overtime_dict.items():
                            if ot_name == name:
                                total_attendance += ot_days
                                
                    results[name] = total_attendance
                    
                # 输出结果
                df_res = pd.DataFrame(list(results.items()), columns=['姓名', '最终实际出勤(天)'])
                df_res['最终实际出勤(天)'] = df_res['最终实际出勤(天)'].round(2)
                
                st.success("✅ 核算完成！")
                st.dataframe(df_res, width="stretch", hide_index=True)
                
                csv = df_res.to_csv(index=False).encode('utf-8-sig')
                st.download_button("📥 下载结果 (CSV)", data=csv, file_name="考勤结果.csv", mime='text/csv')
                
            except Exception as e:
                st.error(f"解析出错，错误信息：{e}")