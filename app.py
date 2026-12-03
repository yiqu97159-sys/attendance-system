import streamlit as st
import pandas as pd

st.set_page_config(page_title="智能考勤核算系统", page_icon="📊", layout="wide")
st.title("📊 智能考勤自动核算系统")

# ================= 侧边栏：后台规则动态配置区 =================
with st.sidebar:
    st.header("⚙️ 考勤规则动态配置")
    st.markdown("请在下方修改规则，系统将实时生效：")
    
    # 规则1：核算月份
    target_month = st.text_input("核算月份 (如: 2026-11)", "2026-11")
    
    # 规则2：打卡格式定义（解决不同系统导出格式不一样的问题）
    st.subheader("1. 基础打卡规则")
    split_char = st.selectbox("上下班打卡分隔符", ["换行符 (\\n)", "空格", "斜杠 (/)", "其他"])
    # 将选择转换为实际字符
    if split_char == "换行符 (\\n)": split_val = '\n'
    elif split_char == "空格": split_val = ' '
    elif split_char == "斜杠 (/)": split_val = '/'
    else: split_val = st.text_input("请输入自定义分隔符", "<br>")

    # 规则3：请假扣减逻辑
    st.subheader("2. 请假扣减规则")
    leave_rule = st.radio(
        "全天请假如何扣减？",
        ("扣减出勤天数 (算缺勤)", "不扣减出勤天数 (算带薪假/调休)")
    )
    min_leave_days = st.number_input("请假多少天及以上算扣减出勤？", min_value=0.5, max_value=1.0, value=1.0, step=0.5)

    # 规则4：补卡与加班
    st.subheader("3. 其他规则")
    add_overtime = st.checkbox("加班是否折算为出勤天数？", value=False)

st.markdown("---")

# 上传组件
col1, col2 = st.columns(2)
with col1:
    att_file = st.file_uploader("1. 上传考勤报表 (必填)", type=['xlsx'])
    makeup_file = st.file_uploader("2. 上传补卡申请", type=['xlsx'])
with col2:
    leave_file = st.file_uploader("3. 上传请假单", type=['xlsx'])
    overtime_file = st.file_uploader("4. 上传加班单", type=['xlsx'])

if st.button("🚀 根据当前规则开始核算", type="primary"):
    if att_file is None:
        st.warning("⚠️ 请至少上传【考勤报表】！")
    else:
        with st.spinner('正在根据您的动态规则核算...'):
            try:
                # 读取考勤表
                df_att = pd.read_excel(att_file, header=2) 
                att_cols = df_att.columns[6:]
                
                # 动态应用打卡规则
                def count_full_days(row):
                    days = 0
                    for col in att_cols:
                        val = str(row[col])
                        # 如果单元格里有指定的分隔符，说明打了两次卡
                        if val != 'nan' and split_val in val: 
                            days += 1
                    return days
                
                df_att['基础出勤天数'] = df_att.apply(count_full_days, axis=1)
                df_result = df_att[['姓名', '基础出勤天数']].dropna(subset=['姓名']).copy()
                df_result['补卡增加天数'] = 0
                df_result['请假扣减天数'] = 0
                df_result['加班折算天数'] = 0

                # 处理补卡表 (补卡默认 +1)
                if makeup_file:
                    df_makeup = pd.read_excel(makeup_file)
                    valid_makeup = df_makeup[
                        (df_makeup['审批结果'].isin(['同意', '完成', '通过'])) & 
                        (df_makeup['补卡时间'].astype(str).str.contains(target_month))
                    ]
                    makeup_counts = valid_makeup['发起人姓名'].value_counts()
                    df_result['补卡增加天数'] = df_result['姓名'].map(makeup_counts).fillna(0)

                # 处理请假表 (动态应用请假规则)
                if leave_file:
                    df_leave = pd.read_excel(leave_file)
                    valid_leave = df_leave[
                        (df_leave['审批结果'].isin(['同意', '完成', '通过'])) & 
                        (df_leave['开始时间'].astype(str).str.contains(target_month))
                    ].copy()
                    
                    def calc_leave(val):
                        val_str = str(val)
                        if '天' in val_str:
                            try:
                                num = float(val_str.replace('天', ''))
                                return num if num >= min_leave_days else 0
                            except: return 0
                        return 0
                    
                    if leave_rule == "扣减出勤天数 (算缺勤)":
                        valid_leave['扣减天数'] = valid_leave['时长'].apply(calc_leave)
                        leave_counts = valid_leave.groupby('发起人姓名')['扣减天数'].sum()
                        df_result['请假扣减天数'] = df_result['姓名'].map(leave_counts).fillna(0)
                    else:
                        # 如果选择不扣减，则请假不计入缺勤（保持为0）
                        pass

                # 处理加班表 (动态应用加班规则)
                if overtime_file and add_overtime:
                    df_ot = pd.read_excel(overtime_file)
                    valid_ot = df_ot[
                        (df_ot['审批结果'].isin(['同意', '完成', '通过'])) & 
                        (df_ot['开始时间'].astype(str).str.contains(target_month))
                    ].copy()
                    
                    def calc_ot(val):
                        val_str = str(val)
                        if '小时' in val_str:
                            try:
                                hours = float(val_str.replace('小时', ''))
                                return hours / 8.0 # 假设8小时算1天
                            except: return 0
                        return 0
                        
                    valid_ot['折算天数'] = valid_ot['时长'].apply(calc_ot)
                    ot_counts = valid_ot.groupby('加班人')['折算天数'].sum()
                    df_result['加班折算天数'] = df_result['姓名'].map(ot_counts).fillna(0)

                # 最终计算
                df_result['最终实际出勤天数'] = df_result['基础出勤天数'] + df_result['补卡增加天数'] - df_result['请假扣减天数'] + df_result['加班折算天数']
                df_result['最终实际出勤天数'] = df_result['最终实际出勤天数'].apply(lambda x: max(0, round(x, 1)))
                
                final_cols = ['姓名', '基础出勤天数', '补卡增加天数', '请假扣减天数', '加班折算天数', '最终实际出勤天数']
                df_result = df_result[final_cols]
                df_result.fillna(0, inplace=True)

                st.success("✅ 核算完成！当前使用的是您在左侧配置的最新规则。")
                st.dataframe(df_result, width="stretch")

                csv = df_result.to_csv(index=False).encode('utf-8-sig')
                st.download_button(
                    label="📥 下载完整核算结果 (CSV)",
                    data=csv,
                    file_name=f'考勤核算结果_{target_month}.csv',
                    mime='text/csv',
                )
            except Exception as e:
                st.error(f"核算出错，请检查表格格式。错误信息：{e}")