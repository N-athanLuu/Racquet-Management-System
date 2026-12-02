import psycopg

inf = "host=localhost port=5432 dbname=tennis user=tennis password=tennis"

if __name__ == "__main__":

    student_id = input("Enter student_id: ")
    manager_name = input("Enter manager name: ")
    class_year = input("Enter class year: ")
    password = input("Enter password: ")

    print("\nCreated an account for " + manager_name)



    with psycopg.connect(inf) as conn:
        with conn.cursor() as curr:
            curr.execute("""
            INSERT INTO players (student_id, name, class_year, password, is_manager) 
            VALUES (%s, %s, %s, %s, %s)
            """, (student_id, manager_name, class_year, password, True))

    conn.commit()


    
        

