import streamlit as st
import pandas as pd
import numpy as np
from datetime import datetime, timedelta

st.set_page_config(page_title="精准考勤核算", page_icon="📊", layout="wide")
st.title("📊 精准考勤核算系统 (横向报表专版)")

# ================= 左侧参数配置区 =================
with st.sidebar:
    st.header("⚙️ 规则与参数配置")
    standard_hours = st.number_input("标准工作时长(小时)", value=8.0, step=0.5)
    max_hours = st.number_input("异常时长上限(小时)", value=15.0, step=0.5)
    early_late_divisor = st.number_input("迟到早退扣除除数", value=8.0)
    lunch_break = st.number_input("系统自动扣除午休(小时)", value=1.0, step=0.5)
    
    st.subheader("排班设置")
    default_shift = st.text_input("默认排班时间 (HH:MM)", value="09:00", help="由于考勤表未提供排班时间，按此时间判断迟到/早退")
    shift_window_hours = st.number_input("排班打卡宽容期(小时)", value=9.0, step=0.5)

# ================= 数据上传区 =================
st.markdown("### 📁 数据上传")
col1, col2 = st.columns(2)
with col1:
    att_file = st.file_uploader("1. 考勤报表 (必填 - 表格横向排版)", type=['xlsx'])
with col2:
    leave_file = st.file_uploader("2. 请假单 (可选)", type=['xlsx'])

# ================= 辅助时间处理函数 =================
def parse_time(t_val):
    """将打卡单元格（如 '09:00 \n 18:00'）转为时间点列表"""
    if pd.isna(t_val) or str(t_val).strip() in ['', 'nan', '缺卡', 'None']:
        return None, None
    
    t_str = str(t_val).strip()
    # 替换所有的 HTML 换行和空格
    t_str = t_str.replace('<br>', '\n').replace(' ', '\n')
    parts = [p for p in t_str.split('\n') if p.strip() != '']
    
    # 过滤掉“外勤”字样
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
        with st.spinner("正在逐行逐列深度解析..."):
            try:
                # 1. 读取横向考勤表
                # header=2 表示第3行（姓名/考勤组/部门...）作为列名
                df_att = pd.read_excel(att_file, header=2)
                
                # 获取所有日期列 (从第7列开始，即 '打卡时间' 之后)
                # df_att.columns[6:] 是 ['日', 2, 3, 4...]
                date_cols = df_att.columns[6:]
                
                # 2. 读取请假单（转为字典加速查询）
                leave_dict = {}
                if leave_file:
                    df_leave = pd.read_excel(leave_file)
                    for _, r in df_leave.iterrows():
                        if r.get('审批结果') in ['同意', '完成', '通过']:
                            date_str = str(r['开始时间'])[:10]
                            leave_dict[(r['发起人姓名'], date_str)] = str(r['时长'])

                results = {}
                default_shift_min = int(default_shift.split(':')[0]) * 60 + int(default_shift.split(':')[1])
                
                # 3. 遍历每一个员工
                for index, row in df_att.iterrows():
                    name = row.get('姓名')
                    if pd.isna(name) or str(name).strip() == '':
                        continue
                        
                    group = str(row.get('考勤组', ''))
                    biz_group = str(row.get('部门', '')) # 用来判断大夜组/哺乳假
                    is_night_shift = "大夜" in biz_group
                    is_breastfeeding = "哺乳" in biz_group
                    
                    total_attendance = 0.0
                    
                    # 4. 遍历该员工这一个月每一天的打卡
                    for day_col in date_cols:
                        # 跳过非日期列（如周末标识）
                        if str(day_col).strip() in ['六', '日', 'nan', '']:
                            continue
                            
                        val = row[day_col]
                        in_m, out_m = parse_time(val)
                        
                        # 如果这天完全没有打卡
                        if in_m is None and out_m is None:
                            continue
                            
                        # 强行拼凑日期用于查请假（假设是 2026-11）
                        date_str = f"2026-11-{str(day_col).zfill(2)}"
                        has_leave = (name, date_str) in leave_dict
                        
                        # 计算出勤时长（扣除午休）
                        work_hours = 0.0
                        if in_m is not None and out_m is not None:
                            work_hours = max(0, get_hours_diff(in_m, out_m) - lunch_break)
                            
                        daily_att = 0.0
                        
                        # ==========================================
                        # 开始应用思维导图逻辑
                        # ==========================================
                        
                        # (1) 超过15小时异常
                        if work_hours > max_hours:
                            if is_night_shift and in_m is not None:
                                daily_att = 0.0
                            else:
                                daily_att = 1.0
                            total_attendance += daily_att
                            continue
                            
                        # (2) 请假逻辑（优先）
                        if has_leave:
                            leave_val = str(leave_dict[(name, date_str)])
                            if '天' in leave_val:
                                try:
                                    days = float(leave_val.replace('天', ''))
                                    if days >= 1: daily_att = 0.0
                                    else: daily_att = 1.0 - days
                                except: daily_att = 0.0
                            total_attendance += daily_att
                            continue

                        # (3) 有排班逻辑 (默认按 09:00 上班)
                        # 只要打卡了，就按有排班算
                        if in_m is None:
                            if out_m is not None and out_m >= default_shift_min + 60:
                                daily_att = 1.0 # 下班卡晚于排班，备注缺卡
                            else:
                                daily_att = 0.0
                        elif out_m is None:
                            # 缺下班卡，按0算（除非公司规定缺下班卡算1天）
                            daily_att = 0.0
                        else:
                            # 正常打卡
                            if in_m <= default_shift_min: # 没迟到
                                if out_m < default_shift_min: # 早退
                                    daily_att = 0.0
                                elif work_hours >= shift_window_hours:
                                    daily_att = 1.0
                                else: # 出勤<9
                                    if is_breastfeeding: daily_att = 1.0
                                    else: daily_att = max(0, (work_hours - 1) / early_late_divisor)
                            else: # 迟到了
                                if work_hours < standard_hours:
                                    daily_att = max(0, (work_hours - 1) / early_late_divisor)
                                elif standard_hours <= work_hours < shift_window_hours:
                                    daily_att = 1.0
                                else:
                                    daily_att = 1.0
                                    
                        total_attendance += daily_att
                        
                    results[name] = total_attendance
                    
                # 输出结果
                df_res = pd.DataFrame(list(results.items()), columns=['姓名', '最终实际出勤(天)'])
                df_res['最终实际出勤(天)'] = df_res['最终实际出勤(天)'].round(2)
                
                st.success("✅ 核算完成！已自动识别横向表格结构。")
                st.dataframe(df_res, width="stretch", hide_index=True)
                
                csv = df_res.to_csv(index=False).encode('utf-8-sig')
                st.download_button("📥 下载核算结果", data=csv, file_name="考勤结果.csv", mime='text/csv')
                
            except Exception as e:
                st.error(f"解析出错，请检查表格格式。错误信息：{e}")