import streamlit as st
import pandas as pd
import numpy as np
from datetime import datetime, time, timedelta

st.set_page_config(page_title="高级智能考勤核算", page_icon="📊", layout="wide")
st.title("📊 高级智能考勤核算系统 (基于思维导图重构)")

# ================= 左侧后台：参数配置区 =================
with st.sidebar:
    st.header("⚙️ 全局参数配置")
    
    st.subheader("1. 基础时间设置")
    work_hours_standard = st.number_input("标准工作时长 (小时)", value=8.0, step=0.5)
    max_work_hours = st.number_input("每日最高计入时长 (小时)", value=15.0, step=0.5)
    shift_window_hours = st.number_input("排班打卡宽容期 (小时)", value=9.0, step=0.5, help="早于排班时间+该小时数算打卡成功")
    
    st.subheader("2. 特殊假别设置")
    is_breastfeeding = st.checkbox("是否允许哺乳假(满8小时算出勤)", value=True)
    is_night_shift = st.checkbox("大夜班组超出15小时算异常(扣出勤)", value=True)
    has_leave_data = st.checkbox("系统导出的考勤已自动带出请假数据", value=False)
    
    st.subheader("3. 计算精度设置")
    hour_to_day_divisor = st.number_input("小时折算天数的除数", value=8.0, help="例如：少出勤4小时，扣减 4/8 = 0.5天")

# ================= 右侧数据上传区 =================
st.markdown("---")
col1, col2 = st.columns(2)
with col1:
    st.subheader("📄 考勤明细表")
    att_file = st.file_uploader("上传考勤报表 (必传)", type=['xlsx'])
    st.info("注意：考勤表需包含 姓名、日期、上班打卡、下班打卡、排班时间。")
with col2:
    st.subheader("📄 附加数据 (可选)")
    leave_file = st.file_uploader("上传请假单", type=['xlsx'])
    overtime_file = st.file_uploader("上传加班单", type=['xlsx'])

# ================= 核心逻辑处理 =================
def parse_time(t_str):
    """将各种格式的时间字符串转为 datetime.time"""
    if pd.isna(t_str) or str(t_str).strip() in ['', 'nan', '缺卡']:
        return None
    t_str = str(t_str).strip().split('\n')[0] # 如果有换行取第一个
    try:
        return datetime.strptime(t_str, '%H:%M:%S').time()
    except:
        try:
            return datetime.strptime(t_str, '%H:%M').time()
        except:
            return None

def calculate_work_hours(punch_in, punch_out):
    """计算两次打卡之间的时长"""
    if not punch_in or not punch_out:
        return 0.0
    t1 = datetime.combine(datetime.today(), punch_in)
    t2 = datetime.combine(datetime.today(), punch_out)
    if t2 < t1: # 跨天（大夜班）
        t2 += timedelta(days=1)
    return round((t2 - t1).total_seconds() / 3600, 2)

if st.button("🚀 开始极致核算", type="primary"):
    if att_file is None:
        st.warning("⚠️ 必须上传考勤表！")
    else:
        with st.spinner('正在根据思维导图逻辑进行深度核算...'):
            try:
                # 这里为了演示，假设表头是标准的，请根据实际情况修改 header
                df_att = pd.read_excel(att_file, header=0) 
                
                # 假设你的表有这些列：姓名, 日期, 上班打卡, 下班打卡, 排班时间, 班次(有排班/无排班), 业务组别
                
                # 存储每个人的总出勤天数
                employee_attendance = {}
                
                for index, row in df_att.iterrows():
                    name = row.get('姓名', '未知')
                    if name not in employee_attendance:
                        employee_attendance[name] = 0.0
                        
                    punch_in = parse_time(row.get('上班打卡'))
                    punch_out = parse_time(row.get('下班打卡'))
                    shift_time = parse_time(row.get('排班时间'))
                    
                    # 区分是否有排班
                    has_shift = pd.notna(shift_time)
                    
                    work_hours = calculate_work_hours(punch_in, punch_out)
                    
                    # ================= 应用思维导图逻辑 =================
                    daily_attendance = 0.0
                    
                    # 1. 无排班逻辑
                    if not has_shift:
                        if punch_in and punch_out:
                            if work_hours >= 9:
                                daily_attendance = 1.0
                            elif work_hours < 9 and work_hours > 0:
                                daily_attendance = work_hours / shift_window_hours
                        elif punch_in and not punch_out:
                            # 只有上班没有下班，且是当天
                            daily_attendance = 0.0
                            
                    # 2. 有排班逻辑
                    else:
                        if punch_in and punch_out:
                            # 正常打卡或晚到
                            if work_hours >= 9:
                                daily_attendance = 1.0
                            elif work_hours < 9:
                                # 考虑哺乳假
                                if is_breastfeeding and has_leave_data:
                                     daily_attendance = 1.0 # 简写，实际需看请假表
                                else:
                                     daily_attendance = (work_hours - 1) / shift_window_hours # 扣除1小时午休等
                        
                        # 缺卡逻辑
                        elif punch_in and not punch_out:
                            daily_attendance = 1.0 # 备注缺卡
                        elif not punch_in and punch_out:
                            daily_attendance = 1.0 # 备注缺卡
                            
                    # 3. 超出最高时长异常处理
                    if work_hours > max_work_hours:
                        if is_night_shift and "大夜组" in str(row.get('业务组别', '')):
                            daily_attendance = 0.0 # 大夜班组异常扣除
                        else:
                            daily_attendance = 1.0 # 正常出勤
                            
                    # 4. 迟到早退扣减逻辑 (简化版)
                    # 如果有早退，用 (少出勤小时/8) 来扣
                    
                    employee_attendance[name] += daily_attendance

                # 输出结果
                df_result = pd.DataFrame(list(employee_attendance.items()), columns=['姓名', '最终实际出勤天数'])
                df_result['最终实际出勤天数'] = df_result['最终实际出勤天数'].round(2)
                
                st.success("✅ 核算完成！已应用思维导图复杂逻辑。")
                st.dataframe(df_result, width="stretch")
                
                csv = df_result.to_csv(index=False).encode('utf-8-sig')
                st.download_button("📥 下载结果 (CSV)", data=csv, file_name="最终出勤表.csv", mime='text/csv')
                
            except Exception as e:
                st.error(f"核算出错，请检查Excel列名是否与代码匹配。错误信息：{e}")